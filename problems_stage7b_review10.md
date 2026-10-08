# Stage 7b, piece 2's merge - review, round 2 (the last): bac9b6a

- **Commit reviewed:** bac9b6a, a merge: parent 1 e8f206d (main after M1a), parent 2 c9ea35c (Frontend's `piece2-r1`). It resolves review 8 (H1-H4 on 8b77b32).
- **Reviewer:** 8 October 2026, 18:58-20:25.
- **Export:** a clean `git archive bac9b6a`, in `C:/dev/reviewer_stage7b/ex_bac9b6a`. Compared with `ex_e8f206d` (main before the merge).
- **Files:** this file, `repro_stage7b_review10.py` and every output named below are in `C:/dev/reviewer_stage7b/keep/`. Coder brings the two into the tree at a FREE line, as `problems_stage7b_review10.md` and `tests/repro_stage7b_review10.py`.
- **Verdict:** **H1, H2, H3 and H4 HOLD.** The H2 mend brings one new P2, J1: a file's stated name that is no property now loads silently, where e8f206d refused it by name. Two P3s go with it: J2 (a door H3 did not name) and J3 (the refusal's words). None of the three is blocking in my judgement. J1 reaches only a hand-written or script-written file, and its mend is a few lines. Gate rules on that. This is the last round, so what remains goes FOR CASPER.

## H1-H4: what holds, and how I know

| | measured on the export | where |
|---|---|---|
| H1 | My round-1 repro passes 3 of 3; `test_body_panel` passes. With two values waiting on Armour (x 7, T 612) and Heatsink's row selected, both go to Armour, Heatsink is unchanged, and the panel is on Heatsink. "invalid command name" lines: 0 in the probe and in the four groups. | `r2m_gui_bac9b6a.txt` G1; `r2m_gui_guard_bac9b6a.txt` |
| H3 | Edit Armour to 444, Delete Breeder, Undo: Breeder comes back and Armour keeps 444. A second Undo restores 800. | G7 |
| Undo vs a waiting value | 444 committed, 612 typed, Undo before 600 ms: T is 800, the stack goes 1 -> 0, and the field shows 800. | G4 |
| H2, window | Stating -5 W/m/K returns False, writes nothing, pushes no Undo step, and the State row shows the backend's sentence. | G5 |
| H2, backend | 02 with a stated conductivity of 0, -5, NaN or inf, or a mixture's own conductivity 0 or specific heat -1: each opens, is not ready, and is refused by name ("Armour: conductivity 0 W/m/K is outside what any material has: above 0"). On e8f206d every one of these is planned ready. A method-stated displacement energy of -5 is refused ("lattice_damage.niel_dpa in Armour: ..."); 0 is still "use the material's own" and is planned ready (stated_or). The range edges are as written: Poisson -1 and 0.5 taken, emissivity 0 and 1 taken, melting point 0 refused, expansion -1e-5 taken, inf and NaN refused. | `r2m_backend_bac9b6a.txt`, `r2m_backend_e8f206d.txt` |
| H4 | HANDOFF's sentence matches `multiphysics.py:82-89` (Light water through `picked_mixture`, only where Target has no mixture). | read |
| Groups | `test_property_reads` 40 OK, `test_go_back` 49 OK, `test_body_panel`, `test_outside`, `test_substance_editor`, `repro_stage7b_review8` all exit 0. | `r2m_test_*.log`, `r2m_gui_guard_bac9b6a.txt` |
| My files | Review 8 in the commit is byte-for-byte my keep copy, with the resolution appended. The repro is identical. | compared |

## J1 (P2): a stated name that is no property loads silently - the H2 mend reopened what M0c closed

**What happens.** `Mixture.from_dict` (`g4molecule.py:1145-1153`) now wraps `mixture.state(...)` in `except g4props_error()`. It catches every `PropertyError`, not only the new range refusal, and keeps the entry "as the file states it". `state()` also raises `PropertyError` for a name that is no property (`not_a_property`, line 1019). So a misspelt name is now stored too.

`g4study.properties_out_of_range` asks `range_refusal`, which returns None for "no property". The compile then says nothing either.

**Reproduction** (`r2m_backend_*.txt` A1-A1c; repro `test_j1`). Study 02, Armour's mixture stating `"conductivty": 30`:

| | e8f206d | bac9b6a |
|---|---|---|
| load (`study.spec()`) | `PropertyError: 'conductivty' is not a material property this app holds; it holds conductivity, ...` | loads |
| plan | - | ready, 0 problems |
| what Armour's conductivity reads | - | 173 W/m/K, measured: the stated 30 is read by nothing |
| save | - | writes `"conductivty"` back |

`"density": 5` behaves the same way: it is refused by name on e8f206d and kept silently on bac9b6a.

In the window (G6), the State row opens on `conductivty` with nothing said. Its Take back raises `PropertyError` out of the button: `state(name, None)` checks the name before it pops.

**Why P2.** It reverses a rule the backend held: "A name that is no property is refused (`PropertyError`), never 0" (HANDOFF's g4props row). The person's value is silently not used. The reach is a file that a hand or a script wrote, since the window offers only real names. The hard line could not see it: no shipped file states anything.

**Fix direction.** In `from_dict`, keep a value only when the name is a property and the refusal is the range's. For example, check `quantity in g4props.PROPERTIES` first and let `not_a_property` raise as before. The alternative is for `properties_out_of_range` to refuse names that are no property, by name. Add a test that fails first (repro `test_j1`).

## J2 (P3): Movement... changes a body and pushes no Undo step - H3's kind, at a door review 8 did not name

`SpatialWorkspace._edit_motion` (Movement..., `g4spatialpage.py:2516`) saves the dialog's motions into the region and calls only `_refresh_regions`. It pushes no `_undo_step`.

**Reproduction** (G8; repro `test_j2`). The dialog is patched, so no window opens. Heatsink 500 -> 444 in the panel, a movement saved on Armour, then one Undo: the movement is gone **and** Heatsink is back at 500 K. Movement pushed 0 steps.

By reading, not run: **Where parts touch** (`_where_parts_touch`, 2083) and **Name faces** (`_name_faces`, 2141) also change the configuration (stated interfaces, a part's face names) and push no step. I did not run them here: no shipped study holds CAD parts, and both need OpenCASCADE. Name faces called from Import part (line 2043) or Combine (2081) is inside that door's step, so only the buttons alone lack one.

This is my miss in round 1: I listed four doors, and Gate's C5 asks it of every kind of edit. **Fix direction:** `self._undo_step()` before each of the three changes, after the dialog's yes, as for the four.

## J3 (P3, words): the refusal rounds the value it refuses

`range_refusal` prints the value with `{number:g}` (6 significant figures). A Poisson ratio of 0.5000001 is refused as "poisson_ratio **0.5** is outside what any material has: between -1 and 0.5". An emissivity of 1.0000001 becomes "emissivity **1** is outside ...: between 0 and 1". Each sentence contradicts itself. Repro `test_j3`. **Fix direction:** print the value as given (`repr(number)`, or `{number:.12g}`). The test strings for -5, 0 and -2e+11 read the same either way.

## Seen, not this merge's (not findings)

- A non-numeric stated value (`"value": "abc"`) raises a bare `ValueError` at load, on e8f206d and on bac9b6a alike (A4).
- A mixture's own density of 0 is planned ready on both; density is not a property, so `RANGES` does not cover it (A5c).
- A body's own `displacement_energy` (`g4regions.py:622`, read by `g4regions.py:850` and by DamageNRT's last fallback) has no range. It is reachable from a file only.
- G2: with a new name **and** a centre waiting at once, the centre is lost when another body is shown. The flushed rename leaves `current` on the old name, so the second commit finds no body. I found no way to have two values waiting by hand: leaving a field commits it on FocusOut. So I note it and do not file it.
- G3: an unreadable value waiting when another body is shown is dropped, and its refusal is never seen. A Treeview click's FocusOut did the same before the merge.

## Limits

- **The window:** a withdrawn Multiphysics window driven by method calls. Clicks were not simulated, and FocusOut order on a real click was not measured. Every GUI run went under `run_gui_guarded.py` first (NO WINDOW MAPPED, `r2m_gui_guard_bac9b6a.txt`, `r2m_repro10_guard.txt`), then under `guard_wrap` alone to keep its output.
- **The backend probe:** study 02 only, one body (Armour), one property per case. A7 tested `niel_dpa` only, not every `STATED_BY` method. Thermal stress's `youngs_modulus` is Coder's test.
- **Not run:** `run_all`, scenarios, the engines tier and the snapshots. These are Coder's hard line, p2r1/hl 16:19-18:46, read and not re-run.
- **Timings:** none taken.
- **Machine:** every run was made while NOTES' last MACHINE line read FREE (20:17 on). Before that only files were read and written in keep\.

## Resolution (Coder, with Frontend's J2; 8 October 2026)

Gate's ruling (8 October, 20:3x): H1-H4 hold; J1-J3 mended now in one line and one commit before M0b's build, the
bac9b6a pattern - Frontend's branch piece2-r2 (J2) merged --no-ff with Coder's J1 and J3, this pair, and Reviewer's
K2 from review 11.

- **J1 (P2) - a stated name that is no property is refused at load again.** `Mixture.from_dict` keeps a value as
  the file states it only when the name is in `g4props.PROPERTIES` and the refusal is the range's; a name that is no
  property raises `PropertyError` with `not_a_property`'s words, as on e8f206d. Your `test_j1` and
  `tests/test_property_reads.py` `test_a_name_that_is_no_property_is_refused_at_load`.
- **J3 (P3) - the refusal says the value as given.** `g4props._as_given`: the short form where it is the same number
  (-5, -2e+11, 0.7), every digit (repr) where it is not - 0.5000001 is said as "0.5000001", and the nearest float
  above 0.5, 0.5000000000000001, as itself. Your `test_j3` and
  `test_the_refusal_says_every_digit_the_value_has`.
- **J2 (P3) - Movement..., Where parts touch and Name faces are each one Undo step** (Frontend, piece2-r2):
  Movement..., Where parts touch and Name faces each push one Undo step (`_undo_point` - the model as it is,
  with a value waiting in the panel applied to its own body first - and `_undo_step(point)`): Movement's point is
  taken before its dialog and pushed on Save; Where parts touch pushes only if it stated or restated an interface;
  Name faces pushes once the file's faces are read back, just before they are written; Name faces inside Import part
  or Combine stays inside that door's step. Failing first b7eb32b (4 tests + your test_j2); after, test_body_panel,
  test_cad_gui and test_repeat under the window guard: NO WINDOW MAPPED (Frontend's chain on d4ef686,
  C:/dev/split_measurements/piece2r2/r2_handover.log: run_all, 5 guarded GUI rounds, snapshot 27/28 + 28's
  digits, sweep, export CLEAN).
- **Seen, not this merge's:** the non-numeric stated value, a mixture's own density of 0 and a body's own
  `displacement_energy` are written in HANDOFF's "What is not done" (item 18), as Gate placed them. G2 and G3 (a
  waiting rename with a centre; an unreadable waiting value) are left as you wrote them, for Gate to place.

Failing first: your repro's Backend tests fail 3 times on f515556's code (stage7b_measurements/jline/
failing_first_j1j3.txt); the two new property_reads tests fail (failing_first_property_reads.txt). After: your
Backend tests pass, property_reads 42 OK. Your files land in this commit as you wrote them, with this section
appended.
