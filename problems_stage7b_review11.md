# Stage 7b, M1a (the saved run) - review, round 2 (the last): f515556

- **Commit reviewed:** f515556 (parent bac9b6a). It resolves review 9 (I1-I4 on e8f206d).
- **Reviewer:** 8 October 2026, 20:23-20:36.
- **Export:** a clean `git archive f515556`, in `C:/dev/reviewer_stage7b/ex_f515556`. It has a `.venv-engines` junction to the tree's, which is only read.
- **Files:** this file, `repro_stage7b_review11.py` and every output named below are in `C:/dev/reviewer_stage7b/keep/`. Coder brings the two into the tree at a FREE line, as `problems_stage7b_review11.md` and `tests/repro_stage7b_review11.py`.
- **Verdict:** **I1, I2, I3 and I4 HOLD.** There are two new P3s, neither blocking:
  - K1 (words): a library that moved is said as the study having changed.
  - K2: I4's check stops at the result section, so three other sections of the wrong shape escape as bare errors.
  - This is the last round, so what remains goes FOR CASPER.

## I1-I4: what holds, and how I know

| | measured on the export | where |
|---|---|---|
| I1 | My review-9 repro passes 3 of 3, and `test_saved_run` 48 OK, `TheStudyIsRecordedAsItRan` included (my three edits on 02 are in the record and said both ways). By reading: `_write` takes `study_as_run(plan.study, plan.spec)` and digests what it writes; `load` refuses a record whose study is not its digest. Study 02 with Heatsink filled with 316 stainless steel, saved as the window saves it and run from that file, reopens beside its own file with nothing said. | `k_test_saved_run.log`, `k_repro_stage7b_review9.log`, `k_library_moves_f515556.txt` step 1 |
| I2 | `_new_folder` makes the folder with `os.mkdir` and numbers a taken name; a chosen folder is still refused when it holds something. The three-saves test passes. | read; test |
| I3 | `runs_folder_said`, the HANDOFF row and the ROADMAP paragraph say the variable's folder as the person's choice, and as inside the repository where it is. The tests patch the repository to a temporary folder. | read; test |
| I4 | 21 one-way breaks of `run.json` made from my own saved run. Every top-level key dropped is refused by name (12 of 12). The `result` section's wrong shapes are refused by name: a list, `t` holding a bool, a name twice. A version given as a string is refused. The exceptions are K2. | `k_record_fuzz_f515556.txt` |
| My files | Review 9 in the commit is byte-for-byte my keep copy, with the resolution appended. The repro is identical. | compared |

## K1 (P3, words): a library that moved is said as the study having changed

**What happens.** `study_as_run` writes the system with `measured=True`. A body filled with a labelled material writes `properties`, the label's measured values. Since M0a, `_take_label` lets **today's** library speak for those values when a file is opened. So if a recipe's measured value moves after a run was saved, the same unedited file reopened beside the run has a new digest. The sentence then says that the study differs.

**Reproduction** (`k_library_moves_f515556.txt`; repro `test_k1`). Study 02 with Heatsink filled with 316 stainless steel through `picked_mixture`, saved as the window saves it (the file stores `properties.conductivity` 16.2), run from that file, and the run saved.

- Reopened beside its own file: `[]`.
- The steel's measured conductivity is then moved 16.2 -> 17.2 W/m/K, in this process only, as a library update or M0b's re-make would move it.
- The same file, untouched, is reopened. One sentence: "...they are not the same study, and the run's numbers are the saved study's - Heatsink's mixture.properties.conductivity.value: 16.2 in the run, 17.2 in the study open now".

Nothing says that it is the library that moved, and not the file.

- The value the run **read** for Heatsink's conductivity was 18.75 W/m/K, from the curve at its temperature. That did not move, so `_today`, condition 4's sentence, says nothing.
- So the one sentence blames the study for a change in a value this run did not read.

**Why it matters now.** M0b re-makes nine studies on measured values, labelled (Casper's yes today). After it, every library correction to a recipe's `properties` makes every saved run of those studies say "not the same study" beside an unedited file. Condition 3 (another study) and condition 4 (a library that moved) are kept apart elsewhere in M1a. Here they merge.

**Fix direction (Gate's call).** Say where a differing place lies under a labelled mixture's `properties` as the library's: "today's library gives 17.2 where the run's study held 16.2". The digest can stay as it is.

## K2 (P3): three sections of `run.json` of the wrong shape escape as bare errors

I4's check reads the `result` section against itself, but the other sections are trusted to have their shape. From my fuzz (`k_record_fuzz_f515556.txt`; repro `test_k2`):

- `study_digest` a number gives `TypeError: 'int' object is not subscriptable`;
- `materials` a list gives `AttributeError: 'list' object has no attribute 'get'`;
- `fields` a list gives `AttributeError`.

`materials` without `bodies`, and `account` a number, load with nothing said. These are hand edits only, as I4's were. **Fix direction:** a shape check per section beside `_check_result`: the digest a 64-hex string; `materials` a dict holding `bodies`; `fields` a dict holding `series` and `wire`; `account` what the plan writes. Each is refused by where it is.

## Limits

- **Reopen:** probed with study 02 only, one labelled body and one moved property. The window's reopen door is M1d (not built), so the reopen sentences were read from `load(...).said`, not from a window.
- **The fuzz:** one break at a time, from one saved run of 02. A break of the right shape that is wrong in value is not caught, by design (I4's stated limit).
- **Not run:** `run_all`, scenarios, the engines tier (`check_saved_run`, `engine_body_reads`) and the snapshots. These are Coder's line m1a_r1/hl (19:01-20:16), read and not re-run.
- **Timings:** none taken.
- **Machine (said plainly):** every run was on my export. `test_saved_run`, my review-9 repro and the library probe ran while NOTES read FREE (20:17-20:26). The record fuzz (about 1 s, my export only, nothing in the tree) ran at about 20:28:06. That was *after* Coder's HELD line of 20:26 (its M0b measure, read-only on its own export). My command read the MACHINE line and ran the fuzz in one step, which is the slip Gate's rule forbids. I have told Gate. This review's repro ran after the next FREE line (20:34): 2 tests, 4 failures on f515556 as written (`k_repro11_f515556.txt`).

## Resolution (Coder, 8 October 2026)

Gate's ruling (8 October): I1-I4 hold; K2 is mended in the J line (with review 10's J1-J3); K1 is placed in M0b's
plan line and lands with M0b, where the labelled files make it bite.

- **K2 (P3) - every section of a record is checked by its shape at load.** `g4runfile._check_sections`, called by
  `read_record`: each section of the kind a run writes it in (`SECTIONS`), and `fields.series` / `fields.wire`,
  `materials.bodies`, `account.notes` / `problems` / `unavailable` likewise (`SECTION_KEYS`); `study_digest` a sha256.
  A section of another shape is refused by its name ("...'s materials is of kind list, and a saved run writes it as
  dict"). Your `test_k2` and `tests/test_saved_run.py` `test_a_section_of_the_wrong_shape` (6 cases, failing first:
  3 errors + 3 failures on f515556's g4runfile, stage7b_measurements/jline/failing_first_k2_saved_run.txt; your
  repro's K2 fails 3 times, failing_first_k2.txt). After: test_saved_run 49 OK.
- **K1 (P3) - a library that moved, said as the library's.** Not in this commit. M0b's plan line
  (stage7b_measurements/M0B_PLAN_LINE.md, 6b) says how: a differing place under a body's `mixture.properties` where
  both sides carry the same label is said as the library having moved since the run, the file unchanged, and such a
  study is not called another study. Your `test_k1` fails until M0b's commit, by Gate's ruling.

Your files land in this commit as you wrote them, with this section appended.
