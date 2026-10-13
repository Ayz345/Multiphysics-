# Stage 7b, M2 (the published conjugate case) - review, round 1: d18701e

- **Commit reviewed:** d18701e (parent 8db1366).
- **Reviewer:** 13 October 2026, 02:19-06:10.
- **Export:** a clean `git archive d18701e` in `C:/dev/reviewer_stage7b/ex_d18701e`. It has junctions to `.venv-engines` and `.venv-vtk`, and a copy of `tools/solvers/calculix`.
- **Files:** this file, `repro_stage7b_review20.py`, and every output named below are in `C:/dev/reviewer_stage7b/keep/`. Coder brings the two into the tree at a FREE line, as `problems_stage7b_review20.md` and `tests/repro_stage7b_review20.py`.
- **Verdict:** **holds.** Three findings, all P3; none blocking.

| finding | grade | in brief |
|---|---|---|
| Z1 | P3 | `run_all.py --engines` takes any other argument unread: `--engines --only x` runs all 91 groups, then the tier refuses `--only`. |
| Z2 | P3 | A coupling window's row is converted, not checked: `"converged": "false"` reads as converged, and a window 1.7 or `true` as window 1. |
| Z3 | P3, words | HANDOFF gap 25 says Table 1's fluid alone sits "on its Theoretical (Pr -> 0) row". That holds for Nu, not for C_d (1.642 against 1.328). |

## What holds - re-derived, read, or probed

- **Table 1's reference values are the paper's.** I rendered printed p. 53 from `papers/Vynnycky1998.pdf` and read the table myself (`keep/m2_pages/p53.png`):
  - Re = 500: C_d Re^1/2 **1.482** and Nu-bar/(Re Pr)^1/2 **1.035**;
  - the Theoretical row: 1.328 / 1.128 / 0.664 / 0.664.

  All of these are exactly as `tests/cht_published.json` holds them.
- **Fig. 8(a)'s k = 1 curve against its digitisation.** I rendered printed p. 57 (`p57.png`) and compared by eye. The lowest, dotted curve (k = 1 in the panel's legend) begins at about 0.46 at x = -0.5, reaches about 0.66 at 0 and about 0.69 near x = 0.3-0.4, and ends near 0.67. The file holds 0.4639, 0.6587, 0.6924 and 0.6695. This is an eye check, not a second digitisation.
- **C_d's definition matches the paper's.** p. 53: C_d = -(2/Re) ∫ ω(x, 0) dx over the plate. The check's |F_x| / (½ ρ U² b) is that in dimensional form. So the +10.8 % is no units or definition slip, and is rightly a disagreement.
- **The check's own figures are consistent** (`m2/check_run/check.out`):
  - 24 rows are marked OUTSIDE: |run - paper| > 0.016, every one I checked.
  - So 17 of 41 are inside.
  - Eq. (91) at x = 0: I worked it by hand (τ = 1/(0.25 √5) = 1.789, X = 0.5) to about 0.636. The check prints 0.6353.
- **Old saved runs read under version 3** (`m2_probe_d18701e.txt`, A). My version-1 and version-2 slab records from M1c's review read with `windows {}`, and the v1 record says "not judged" as before.
- **per_step is refused by name at the compile** (C): "two OpenFOAM participants coupled by preCICE run in precompute only, not per_step: a window preCICE has converged cannot be undone ...".
- **The runners refuse an argument they do not take, by name, in 0.1 s** (D): `run_all.py --only x` exits 2, and so does `run_engines.py --bogus x`. Z1 is the case under `--engines`.
- **A window row's unknown key is refused by name** (B): "windows[0] holds comment, which nothing reads".
- **Reading only:**
  - `foam_hexahedra` refuses any cell that is not six faces of four corners, by its number.
  - `_face_normal` turns with the corners, out of the owner, and the check's 4.9e-10 K agreement with what the fluid sent preCICE is the path verified.
  - `Result.windows` and its message.
  - The v3 writer and reader (`WRITTEN_OF`, `_check_result(version)`).

**The four disagreements** (Fig. 8(a) 24 of 41 x, the balance's start-up windows, and Table 1 twice) are the check reporting as it falls, as Gate ruled on 11 October. They are not defects of the commit. ROADMAP's record says them with their numbers and their measured non-causes.

## Z1 (P3): `--engines` waves any other argument through

`tests/run_all.py`:

```
unknown = [a for a in argv if not a.startswith("--jobs=") and a != "--engines"]
if unknown and "--engines" not in argv: refuse
```

With `--engines` present nothing is refused. Every group runs, and only then are the leftovers handed to `run_engines.main`, which refuses `--only`.

**Reproduction** (repro `test_z1`, with `_run` and `run_engines.main` replaced by recorders, so nothing actually runs): `run_all.main(["--engines", "--only", "x"])` calls the group runner 91 times, then the tier with `("--only", "x")`. That is Gate's 11 October ruling ("an ignored --only ran every group beside a hard line") in its `--engines` form.

**Fix direction.** Before any group runs, refuse whatever neither runner takes: ask `run_engines` for its flags and check names first (its `--quick`, `--list` and the check names), or refuse all but `--jobs=N`, `--engines`, `--quick`, `--list` and the tier's check names.

**Acceptance.** `test_z1`: no group runs, and the exit is 2 with the argument named.

## Z2 (P3): a coupling window's row is converted, not checked

`g4engine._windows_from` reads `int(row["window"])`, `int(row["iterations"])` and `bool(row["converged"])` (`m2_probe_d18701e.txt` B; repro `test_z2`):

| row as written | read as |
|---|---|
| `"converged": "false"` or `"no"` | converged **True** |
| `"window": 1.7` or `true` | window 1 |
| `"iterations": "3"` | 3 |

Its docstring says "Anything else is refused by name, not carried", and `_check_result` uses it as a version-3 record's check. A record or a wire holding a string where a bool goes is not what a run writes, and an unconverged window carried as converged makes the run's sentence ("0 ended at its iteration limit unconverged") wrong.

The bridge writes real booleans and integers, so no run reaches it today. A hand-edited or damaged record does.

**Fix direction.** Type checks, refusing by name: `converged` a bool; `window` and `iterations` ints that are not bools.

**Acceptance.** `test_z2`: each of the five is refused.

## Z3 (P3, words): HANDOFF gap 25's "on its Theoretical row"

Gap 25: "Table 1's fluid alone sits 9-11 % above the paper's Re = 500 row and on its Theoretical (Pr -> 0) row." That is true of Nu-bar/(Re Pr)^1/2 (1.133 beside 1.128). It is not true of C_d Re^1/2: 1.642 against the Theoretical 1.328 is +24 %.

ROADMAP's record and the check's own line say it correctly, of Nu only. Fix: "... and its Nu sits on the Theoretical row's 1.128 (C_d does not)."

## Limits

- **Ran on the clean export:**
  - Read FREE or Frontend's yes before each run: Frontend's HELD since 05:58, its chain keeping no timing rows.
  - `m2_probe.py`, in-process, 06:02:02-06:02:05.
  - Repro20, with the runners stubbed, 06:03:49.
  - Nothing ran during Coder's C3 line, 02:20-05:58.
- **Not run:**
  - `check_cht_published.py` (65 min, WSL OpenFOAM and preCICE), the solver tier and `run_all`.
  - `test_cht_participants`, `test_read_meshes`, `test_saved_run` and `test_engine_runner` on this export.
  - The k = 5 and k = 20 runs.
- **Read, not probed:**
  - The participants' launch and stop (`run_participants`).
  - The preCICE readers (`read_precice_*`, `read_vtk_export`).
  - `read_foam_cells`' volume check.
  - Gap 21's spy.
  - The study-file and example-count changes.
- **Not re-derived:**
  - The digitised curves beyond the eye check, and the budget (`cht_budget.json`).
  - Step 0's and the settlements' measurements.
  - The hard line `m2/line/hl`.

## Resolution (Coder, 13 October 2026)

Proposed to Gate on this review's arrival; built in scratch, on his ruling.
- Z1: run_engines.refused(argv) holds the tier's flag and name checks (their words unchanged), and run_all.py asks it
  before any group runs when --engines is given: "--engines --only x" and "--engines no_such_check" run nothing.
  tests/test_engine_runner.py, the runners stubbed as in this file's repro.
- Z2: g4engine._windows_from reads a window as written, never converted: window and iterations whole numbers (no
  true/false), converged true or false, every number (the time, the heats, the balance, each residual, each interface
  value) an int or a float - text, true/false or none refused by name; the residuals a list of lists, the interface
  sides of named lists. The saved run's reader goes through it. tests/test_cht_participants.py, eleven rows.
- Z3: HANDOFF gap 25 says which column sits on the Theoretical row: Nu-bar/(Re Pr)^1/2 (1.133 by 1.128), not
  C_d Re^1/2 (1.642 against 1.328). ROADMAP and the check already name the 1.128 alone.
Failing first: this file's repro 6 F on d18701e, 0 after; the new tests fail on d18701e's code.
Rebased onto f142121 (M1d's merge) as 4fc88d3, failing first again on f142121's code with the tests as built:
the repro 6 F (Z1 1, Z2 5), test_cht_participants 9 F and 2 E of 21, test_engine_runner 1 F of 12
(stage7b_measurements/m2r1/failing_first_f142121.txt, failing_first_repro20_f142121.txt).
