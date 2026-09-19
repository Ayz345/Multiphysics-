# Stage 5d's starting evidence: what a re-resolve does to a saved study

Found at the end of stage 5c, 19 September 2026. This is an investigation, not
a review. Coder ran it on clean exports of `9638361` and `28d0208` while the
stage's final suites ran on the tree:
- three root-cause investigators, one each for 05, 08 and 11;
- a sweep of 44 files over seven app paths;
- two skeptics per root cause, told to refute it and to test the proposed fix
  against every other file;
- a synthesis.

No skeptic refuted a root cause, and every one of them corrected something.
The synthesis below keeps the corrected versions.

**What changed after it was written:**
- `tests/reopen_sweep.py` now compares a physics fingerprint (`6bfbbdc`). One
  re-resolve gives back 17 of 44 by what would run. The 18 below counts
  `pellet_study`, whose extra wire carries nothing, as the same.
- The ROADMAP and HANDOFF framing it corrects has been corrected.
- The six stray files in its incident note were removed by Coder before any
  commit.

**Where things are kept:**
- The fix designs it names are in scratch copies, not committed. They are kept
  with the full agent record, outside the repo, at
  `C:\dev\stage5c_measurements\reopen_investigation\`: `c05_fix_abc.patch`,
  `patch_fix08.py`, `fix11_clean.diff`, `sweep_fix_experiment.diff`,
  `sweep_paths.py`, `investigation.json` and `journal.jsonl`.
- File and line references are to `9638361`.

## Evidence: shipped studies that do not survive the app's re-resolve

**What was run.** Every result below comes from clean exports: `inv_tree` (9638361) and `base_tree` (28d0208), or from agents' own copies of them.
- **Harness:** open the file through `SystemFlow._open_study` with the file dialog mocked, then `flow.study.resolve(flow.view())`, then `compile_study`.
- **Checks on the three failing studies:** three root-cause investigations (05, 08, 11). Two adversarial reviewers checked each one in separate copies. None of the six refuted a root cause; each corrected something.
- **Sweep:** 44 files (28 studies and 16 engine examples) over 7 paths (as saved, open, open+resolve, twice, save/reopen, resolve/save/reopen, API load+resolve). It uses a physics fingerprint: compiled domain classes, their regions and params, engine blocks, and wire maps.
- **Runs:** 05, 08, 11, 14, 19 and 20.

Nothing was edited in `C:\dev\Geant4app`, apart from two incidents listed at the end.

## 1. Per study

In all three studies the saved file is legitimate and compiles as saved and as opened. The resolver is at fault, and each failure is identical at 28d0208, so all three predate stage 5c.

### 05_dry_cask

Refusal: *"depletion.bateman in Fuel: cannot configure decay_chain: list at least one nuclide"*.

**Cause 1: the resolver walks the capability's requirements, not the method's.** The pinned seeding (`g4study.py:703`), the queue (`:767`) and `_derive_couplings` (`:1047`) all push `cap.requires + method.requires`.
- decay_heat has `requires=['activity']` at capability level (`g4catalog.py:1311`).
- The saved method standard_curve reads nothing: `DecayHeatStandardCurve.REQUIRES=()` at `g4nuc.py:248`.
- `activity` is a state, not a driver, so the resolver adopts `depletion.bateman` with empty defaults (`:911`). `DecayChain` then refuses (`g4physics.py:1079`).
- A fresh interview hits the same refusal: answering heat_source@Fuel with decay_heat/standard_curve. So this is not only an open-path problem.

**Cause 2: the whole-model heat domain is narrowed.** heat.lumped is saved with `where=[]`, and `_claim` (`:953`) claims it only at `('temperature','*')`. A body-level ask therefore misses the owner, and `_adopt` (`:907-908`) appends the body in place on the pinned domain: `[]` becomes `[Overpack, Cladding, Fuel]` and Basket is dropped.
- Today the refusal hides this.
- Fixing cause 1 alone gives Fuel 140,509.9 K against 667.334 K saved, mass_flow 0.0 against 0.322, and creep 6.7e25 against 0.001. Both reviewers reproduced this.

**Reviewer corrections:**
- **Reopen is still not "as saved" after the proposed fix.** gas_release.booth really reads dpa (`REQUIRES=('dpa','temperature')`), so the re-resolve still adds lattice_damage.niel_dpa, radiation_field.geant4_table and a Geant4 precompute engine. The saved study runs with dpa at zero. After a save and reopen these additions are pinned. This breaks the "reopen as saved" invariant; it is not a side note.
- **The method-reads fix has limits.** It filters capability requirements by the backend's `REQUIRES`, but inputs that only the backend declares are still never walked:
  - neutron_flux for semiconductor_damage.lifetime_damage;
  - heat_source and temperature for two_phase.correlation;
  - temperature for species_transport.profile_1d.
  One reviewer found this.
- **Seven (capability, method) pairs** carry a catalog requirement their backend does not read. Both reviewers enumerated the same seven.

### 08_electrolyzer

Refusal: *"thermal_stress.gradient_1d in Stack: … Stack is solved as one temperature, which has no gradient to cause it"*.

As saved, the file leaves fatigue_usage@Stack, mass_flow@Stack, moles@Stack and heat_source@Coolant unfed. The compiler notes each as zero.

On re-resolve:
1. reliability.degradation_linked requires fatigue_usage (`g4catalog.py:1459`), so fatigue.miner is adopted with defaults (sigma_f 0), and it needs stress_vm.
2. `_recommend` (`:812-829`) ranks gradient_1d and constrained_1d equal at (0,0,0). The stable sort keeps catalog order, so gradient_1d is picked.
3. `ThermalStressGradient.check` (`g4mech.py:305-316`) refuses it beside the pinned lumped heat.
4. The same resolve also narrows heat from `[]` to `['Stack']`, dropping Coolant, and adds a heat_load at `'*'`, flow_schedule and chemistry.kinetics.

**Reviewer correction.** Causal isolation (`sk1m_causal.py`) shows two things:
- Holding only fatigue_usage@Stack as "none" lets it compile.
- Removing only gradient_1d from the ranking also lets it compile.

The narrowing is not needed for this refusal. So the ranking defect is half the root cause, not optional hardening. With the investigator's A+B fix, one ordinary action still gives the identical refusal:
- Add phenomenon fatigue at Stack on opened 08.
- Switching reliability to degradation_linked in 15 or 19.

Also: the file's load id `mass_flow` is not in `g4catalog.LOADS`. The resolver (`:665`) and `g4compile._applied_sources` (`:350-351`) both drop it silently. It does not cause the refusal.

### 11_heart

Refusal: *"Contact Cell1 / Cell2: nothing says which face of Cell1 it touches"*.

**The adoption chain:**
1. electrophysiology (pinned, `where=[]`) requires moles.
2. The compiler supplies moles from each body through SpeciesInventory (`g4domain.py:4421`), but moles is not in the resolver's `FROM_MIXTURE` list (`g4study.py:50`). The resolver therefore adopts chemistry.kinetics.
3. Chemistry needs temperature, so heat.stack_1d is picked at rigor "design", which brings heat_load.
4. `HeatStack1D.contact_face('auto')` returns None for touching planar boxes (`g4domain.py:3193`), and `_check_stack_contacts` raises (`:4513`).

Separately, electrophysiology's `where=[]` is narrowed to `['Cell6','Cell1']`, the two goal bodies (`:907-908`).

**Reviewer corrections:**
1. The mechanism wrongly says conduction is off as saved. `studies/11_heart.json` line 407 has `"conduction": true`, and conduction is on in both compiles. What changes is that a HeatStack1D now owns a body temperature. Both reviewers found this.
2. The refusal needs only the adoption chain. The narrowing fix alone still refuses. The narrowing is a separate wrong-answer bug that the refusal hides: stopping only the adoption compiles, but Cells 2-6 never activate (Cell6 peak 0.0, against 0.3 at 0.412 s as saved).
3. There is a third defect: `_recommend` picks stack_1d for touching planar boxes, which the compiler always refuses.
   - 11 + chemistry@Cell1 and 11 + goal temperature@Cell3 still refuse under the proposed fix (one reviewer each).
   - The sweep's API path (load, then resolve with nothing pinned) fails with the same message on 12 of the older studies: 02, 06, 07, 08, 10, 11, 12, 14, 15, 18, 19 and 20. One reviewer found the same failure in fresh app-built resolves from the goals of the same 12 studies, so two sources agree.

## 2. Common causes

The failures come from three resolver defects in `Study.resolve`, plus one variant of the first. The resolver side dates from the initial commit 28049d6 (2026-09-06; one reviewer re-checked this with read-only `git log -S`). Commit 297634e (2026-09-12) exposed it on the open path: open started pinning domains and going straight to the review page.

| | Defect | Where | Hits |
|---|---|---|---|
| D1 | An empty `where` is read as one place `'*'`, while the compiler reads it as every body (`g4domain.py:198-203`). Body asks miss the owner, and `_adopt` narrows the domain in place. Needs are pushed at `'*'`, so a 0 W heat_load is adopted on every body and displaces stated per-body loads. | `g4study.py:704, 907-908, 953, 1049` | 16 files lose bodies; 19 loses its loads |
| D1b | `_adopt` also widens a pinned explicit `where` through a driver's default, copying a stated power onto new bodies. | `:741-747`, `:907-908` | 10, 18, 20 |
| D2 | Needs the saved file left unfed are filled with catalog defaults, including capability requirements the method does not read. | walk `:718-768` | 05 (bateman, and Geant4 for dpa), 08, 11, 15 (Geant4) |
| D3 | The recommender picks a method the compiler always refuses beside the kept physics. | `_recommend :812-829` | 08 (gradient_1d beside lumped), 11 (stack_1d between planar boxes) |

Each refusal needs D2 and D3. D1 is what turns a fixed refusal into a silently wrong answer.

**Correction to the working-copy ROADMAP.md and HANDOFF.md.** They frame stage 5d as "05 loses a stated list, 08 a body's resolution, 11 a contact's face; … something the file stated was re-derived from defaults" (`ROADMAP.md:1251-1253`). The evidence says the reverse for all three refusals. Every pinned param survives. What breaks is:
- things the file left unstated being filled with defaults (the bateman chain, gradient_1d, a stack_1d contact face the file never had);
- a whole-model scope being narrowed.

## 3. Other findings from the sweep

In the table, "Pre-5c" means the result is identical at 28d0208.

| Finding | Pre-5c? | Verified? |
|---|---|---|
| **19_satellite, one re-resolve:** wired True, but its 120, 40 and 6 W loads reach nothing (note: "nothing in this model reads heat_source"). Avionics goes from 200.285 K to 18.940 K. The second resolve restores the loads by accident; Array is still dropped. The working copy records only "loses three heat-load wires and is still wired". | yes | yes (sweep, 3 reviewers, 08 investigator) |
| **22 silent physics changes** on one re-resolve: 01, 02, 03, 06, 07, 09, 10, 12-18, 20-27. Same connection list, different model. Runs: 14_lpbf Track 353 K to 169,936 K (sweep only). 20_ev_crash: Cabin 126,969 K, Firewall dropped (investigator and one reviewer), ModuleB runaway flips (sweep). 18: Structure 18,860.7 K (investigator only). 03: only Canister keeps heat. | yes | runs of 14 and 18: single source |
| **`tests/reopen_sweep.py` (fd4a8ab) cannot see any of that.** "same" means wired plus an identical `model.connections`, and 21 of 28 studies have no connections at all (hash d751713988 = md5 of `'[]'`). Its "one re-resolve gives back 39 of 44" is 18 of 44 by compiled physics: 04, 28 and the 16 examples. | n/a | yes (read the file; 5 agents made the same point) |
| **Not idempotent:** 25 of 28 studies (all but 04, 27, 28) change on a second resolve. All 16 examples are idempotent. This matches reopen_sweep's "twice: 19". | yes | yes |
| **Damage persists through a save:** open, resolve, save, reopen, and 05, 08 and 11 refuse before any resolve. | yes | yes |
| **Save drift:** mass fractions move in the last digit in 01, 10, 11, 12, 13 and 17 (`SystemSpec.to_dict` renormalises). 11 changes again on a second save, then holds. A 12_implant run moved 0 of 35 signals. | yes | sweep only |
| **pellet_study:** one re-resolve adds an `engine_openmc_per_step heat_source@Fuel` wire that carries nothing; 18 of 18 final signals are identical. At 28d0208 the same path was worse (OpenMC dropped); 5c improved it. Possible fix: `_wire` skips a port an engine surrogate already feeds. | partly 5c (improved) | yes |
| **API path (`Study.load`, then resolve):** 14 of 15 listed older studies are not wired, and all 16 examples lose their engines or params, because `Study.load` pins nothing. The app never takes this path; tests and scripts do. | yes | sweep only |
| **The compiler lets a domain displace a stated load** with a note instead of a refusal, against the one-writer rule (19). | yes | yes |
| Fresh 05 with decay_heat/from_inventory still refuses: bateman is adopted with an empty default chain. | yes | one reviewer |
| **Frozen-27 snapshot:** `test_study_files.py` gives "ALL OPEN AND RUN", 196 checks, on the base tree and on every fix copy. `study_snapshot.py` never calls resolve. | n/a | yes |

Nothing in the re-resolve defects is new in 5c. Engine pinning and `adopted_by` changed nothing for 05, 08 or 11.

## 4. Recommended fix

Four independent designs were built and verified in scratchpad copies:
- 05: `c05_fix_abc.patch`, about 50 changed lines;
- 08: `patch_fix08.py`;
- 11: `fix11_clean.diff`, about 80 lines;
- sweep: `sweep_fix_experiment.diff`, about 43 lines.

They agree on F1 and F2 below.

**F1. An empty where means every body, in the resolver too.** Add `_places(domain, view)`, returning `list(domain.where)`, else the filled bodies, else `view.names()`, else `[GLOBAL]`. Use it at `:704`, in `_claim` (`:953`) and in `_derive_couplings` (`:1049`). `_adopt` (`:907-908`) never appends to an empty `where`.
- This fixes 19 exactly. The narrower "do not narrow a pinned domain" (05's option B) leaves 19 at 18.965 K after every re-resolve: consistent, and wrong.
- Loose ends the reviewers found:
  - claim both `'*'` and each body, or a later `'*'` push can bring in a second writer;
  - the walk still pushes an adopted domain's needs at `'*'`;
  - widening a pinned explicit `where` (10, 18, 20) needs 05's option C (a driver's default never widens a pinned source domain), which is verified.

**F2. Hold what the file left unfed.** On open, record every need of the file's domains that nothing in the file supplies, and make resolve skip it. Three variants are verified:
- serialized `Open(answer='none')`, written into the file on save (08);
- a transient `left_as_saved` (11);
- a probe resolve that adopts nothing (sweep).

All three share a regression: a goal the user adds later is swallowed. For example, 09 + goal temperature@T1 compiles with no owner and no question, the run returns None, and it still reports wired True. The same happens for 05 + dpa@Fuel and for 03 + neutron_flux@Waste.
- A key-based goal exemption is verified only on the transient variant (`sk1_fixg_tree`, `sk2_fix2`). Its 44-file cycle is identical to the unrepaired fix.
- **I recommend the transient variant with that exemption.** It writes nothing new into saved files.
- Untested: whether the hold must be released when the user changes the method that needed it.

**F3 (only 05's fresh interview path needs it; F2 already covers reopen). Walk what the method reads.**
- `register_backend` records `Method.reads`, and a new `Study._needs` is used at `:703`, `:767` and `:1047`.
- It must call `g4catalog._ensure_registered()`. Without that, a process that has not imported g4domain still refuses on its first resolve; both reviewers showed this. g4autofill, g4sweep, g4llm and g4modeldraft do not import g4domain.
- `_driver_default` (`:846`) is left as it is. Moving `activity` into the method instead was rejected: standard_curve would then become the provisional heat source in every study.

**F4. The recommender must not pick a method the compiler is guaranteed to refuse.**
- 08's option C adds a `NEEDS_PROFILE` flag and is verified for 08 (+ Add phenomenon fatigue compiles with constrained_1d). It is incomplete: chemistry.cell_kinetics, species_field.cell_inventory and contact.elastic_1d need the flag too.
- For stack_1d between planar boxes (11, and the 12 studies on the API path), **no fix has been designed or tested**.
- Without F4, the refusals stay one ordinary action away.

**What F1+F2 change:**
- **Frozen-27 snapshot:** untouched by construction, since F2 runs only in `_open_study` and F1 only inside resolve. The test output is identical.
- **16 examples, open plus re-resolve:** identical to 9638361 in to_dict, compiled domains and wiring, under every variant. pellet's extra wire stays; it predates the fix.
- **27 older studies:** 26 of them deliberately change, and every change lands on the opened state (after one resolve, domains, where, params, engines and compiled blocks equal the opened study for all 28). Saved and re-resolved runs are identical for 01, 05, 06, 08, 11, 14, 15, 19, 20 and 27.
- **Fresh resolves:** compile is identical across all 44. The displayed couplings change in godiva and pincell. In 46 of 112 synthetic fresh cases, heat stays on every body instead of being narrowed; none changes wired status.
- **API path:** not fixed.

**Tests:**
- One existing test breaks: `tests/test_coupled_study.py:430-441 test_r3_f2_one_the_model_alone_reads_still_compiles`. It asserts that study 15's drift (a Geant4 engine plus heat_load) appears. Rebase it to pin `radiation_field/geant4_table@Die` (and `heat_load/profile@Heatsink`) before the resolve. That gives heating `['geant4']` and wired True, verified on both trees.
- New guards, each failing on 9638361 unless noted:
  1. reopen_sweep's resolve column compares the physics fingerprint, not connections (fails for 26).
  2. Resolving twice equals resolving once (fails for 25).
  3. 05, 08 and 11 survive open, resolve, save, reopen and resolve with `wired True []`, and 11 keeps electrophysiology `where == []`.
  4. After one resolve, 19 keeps its three load wires and has no "nothing reads heat_source" note.
  5. 09 + goal temperature@T1 gets an owner. This passes on 9638361 and guards F2's regression.
  6. With F4: 08 + Add phenomenon fatigue is wired.
  7. With F3: the fresh 05 case compiles in a process that imports only g4study and g4catalog.

**Risk:**
- Four designs agreeing lowers the design risk. But every design had a gap that only adversarial review found (import order, swallowed goals, 19), so expect at least one more round.
- There is a behaviour change: under 08's variant, 7 method switches that used to compile are refused (09 and 21-26, thermal_stress to gradient_1d; the base tree had silently added a heat model). The transient variant has not been tested for this.
- All patches exist only in scratchpad copies. Applying them with GNU patch converted CRLF line endings to LF.

## 5. Scope options

- **(a) Fix inside 5c before its done-when.** About 120-150 lines across g4study.py, g4interview.py and tests, plus a rerun of the final suites. The risk is high: this reopens the resolver, the code that took three review rounds in this stage, while the final suites are running. It also contradicts the working copy's plan, which gives this its own stage and plan. Not recommended.
- **(b) A separate task before stage 6. Recommended.** This is the stage 5d the uncommitted ROADMAP.md (`:1218-1268`) and HANDOFF.md (about line 162) already describe. Amend it:
  - correct its framing (section 2);
  - make its first step a fingerprint-based reopen_sweep, so the starting number is 18 of 44, not 39;
  - core scope F1 + F2 with the goal exemption + the test rebase, with F4 in scope because stage 6 builds contacts and faces on this resolver;
  - leave F3, the API path, pellet and load displacement as named decisions.

  The effort is moderate: working fixes exist, so this is one or two review rounds, and the risk stays inside g4study.py and g4interview.py. For 5c itself, correct only the text in its record: "39 of 44" and "19 loses three wires" understate what happens (26 of 27 older studies change physics; 19 drops about 181 K).
- **(c) Record only.** Near-zero effort, but the risk is real: any edit on the review page silently changes 26 of the 27 older studies (14_lpbf at 169,936 K, 20's thermal runaway flipping), and stage 6 would build on that. Not recommended beyond the 5c text fix above.

## 6. Open questions for Gate or Casper

1. May the resolver ever change a pinned domain's `where`? The evidence says never narrow, and never widen through a driver's default. Widening through a user's own edit is undecided.
2. How is "left unfed as saved" recorded: as visible, serialized "none" answers (the review page labels them "leave it at zero" even for moles, activity@Fuel and niel_rate@Die, which the compiler does not treat as unfed), or as a transient hold? What releases the hold: a user goal (exemption verified), a method change (untested), an added phenomenon?
3. For 05's dpa: should a reopen keep it at zero as saved, or offer the Geant4 precompute as a question? Today a quick run silently starts Geant4.
4. Should a domain that displaces a stated load be refused under the one-writer rule instead of noted (19)?
5. Should `Study.load`, or one shared open helper, pin, so that scripts and tests get the study the app gets?
6. Is F4 (the ranking fix) 5d's work or stage 6's? F3's? What does "the same file" mean for the 27 unresolved exports (`ROADMAP.md:1264-1268`)?
7. The uncommitted ROADMAP.md (`:1218`) and HANDOFF.md say 5d was "approved by Casper on 20 September 2026". Today is 19 September. Please confirm whether that approval exists before anyone treats it as given.
   *(Coder: the date is Gate's, relayed from Casper; it is asked of Gate in the done-when request.)*

**Incidents:**
- An investigator wrote `C:\dev\Geant4app\fresh_A1B.log` at 19:09 and deleted it seconds later; it is gone.
- Six files an 08 reviewer wrote are still in the live repo root, untracked (`git status` shows them): `sk1m_{st_fix,ex_fix,ex_ref}.{json,err}` (0 or 156 bytes, 19:26). I have not removed them, per the hard rules. They should be deleted once the suite finishes and before any `git add -A`, by Codex or by us. *(Coder: deleted, before any commit. Each was an empty output or a Python "can't open file" error from a command run with the repo as its working directory; nothing read them.)*