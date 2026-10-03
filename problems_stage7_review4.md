# Review of stage 7, milestone 2 - round 2 of 2, the last: review 3's resolution

Reviewer, 3 October 2026. Commit `abb8cd5` (parent `e2936ed`): H1, H2 and H3
resolved as Gate ruled them, and one older defect H1 exposed (a band not
asymptotic carries its distance to the finest level, Gate's option (i)).
Checked against my round 1's acceptance lines (`problems_stage7_review3.md`),
Gate's rulings of 3 October and its three asks for this round: (1) the band on
the example holds the closed form, and what the summary says of the verdict;
(2) no domain-knob converge answer in the shipped files moved; (3) study 28's
snapshot gains no signal. My round-1 files landed as I left them (the probes
byte for byte; the report once the tree's CRLF is normalised).

Where things ran: clean `git archive` exports of `abb8cd5` (459 files = its
tree) and `e2936ed` in `C:\dev\reviewer_stage7\`, each with a junction to
`.venv-engines` and a copy of `tools/solvers/calculix`; study 28 run whole on
each commit (OpenMC in WSL, preCICE, meshfem), one at a time, with Coder told
before and after. Nothing ran in the tree.

Probes: `tests/repro_stage7_review4.py` (T1, T2), and round 1's
`tests/repro_stage7_review3.py` S5 re-run. They print and never assert.

**Verdict. M2 holds.** Every finding of round 1 is resolved as measured, all
three of Gate's asks hold, and this round found nothing new to file.

| | Resolved | Measured |
|---|---|---|
| H1 | yes | T1, the shipped pellet ladder on `abb8cd5`: ratios [1.7266, 1.9428] from the meshes made, order 2.98 "on h from the meshes made ... 0.9004, 0.5215, 0.2684 mm, where 0.0018, 0.0009, 0.00045 were asked"; not asymptotic, so no correction: the study's value 1433.96 K, "+/- 11.22 K: 5.389 from this setting to the finest level tried, and the finest's 5.826 on an assumed order"; the summary says "at least one ladder was outside its asymptotic range" and "read it as an indication". The cost line now reads against the meshes made. `_size_of` and the h read only the named engine's meshes (the tests' stand-in ladder and two-engine case) |
| Option (i) | yes | the band reaches the study's own value: [1422.74, 1445.18] K holds the closed form **1426.31 K** - Gate's ask (1) |
| H2 | yes | S5: a bare `fraction_above` against `chf_margin` (a minimum) - `of_goal` no longer takes its value, and the compile refuses: "its criterion chf_margin is a minimum - chf_ratio must stay above 1.3 - so the share over it is the share that meets it ..." |
| H3 | yes | T2: study 28's account now reads "1288.24 K at (-1.347e-05, 5.562e-06, -0.01067) m ...; within 3.88 K of it (1% of the field's spread) at 7 places, from (..., -0.01229) to (..., 0.01063) m" - the plateau along the axis said, the same largest value as `e2936ed` |

**Gate's asks.**
- (1) above: the band holds 1426.31 K; the verdict's words say not asymptotic
  and an indication.
- (2) Study 27, the one shipped converge study on a domain knob, on both
  commits: estimate **725.3526733221922 +/- 0.10239943743131041** on each, to
  the last digit; ratios [2, 2, 2] (the app's own nodes make the count asked);
  only words added - "h is the setting itself: the app's own grid makes the
  count asked". The pellet example is the only estimate that moved, as the
  READY says.
- (3) Study 28 run on both commits: **15 recorded signals, the same names**
  (digest e9e113c721847b57 on each); the near-band comes from the recorded
  field the reduction read (`Result.read_from`, 3 entries), not a signal.

**Also measured.** `tests/test_field_questions.py` 36/36 and
`tests/test_field_goals.py` 35/35 on `abb8cd5`; the field-questions file on a
clean `e2936ed`: 7 fail or error and 1 skips (the READY says 8 fail or error -
the eighth is the skip, by my count). The sweep `--enforce` on `abb8cd5`: HELD,
0 of 924, and 0 cells moved against my `e2936ed` sweep's JSON.

## What is not a defect

- **Study 27's word "asymptotic" beside an order of 0.81 against a formal 2**
  is older than this stage and unchanged by it ("converging cleanly but below
  the scheme's own order"); noted only because H1's words now sit beside it.
- **A uniform field's place** (the screening study's T1 at 283.15 K
  everywhere, milestone 1's R1) has a spread of 0, so its band is 0 and the
  near count is every place, the same as its exact ties - harmless words.

## Limits

Ran on clean exports: T1 on both commits, T2 (study 28 whole) on both, S5,
the two test files, the sweep `--enforce`. Not run by me: run_all, scenarios,
the solver tier, `tests/check_field_questions.py` (its converge case is T1's
example, run through `run_study`), the snapshots, the sweep's `--selftest` -
Coder's, on the tree, 3 October 00:49-02:46, with Gate's word before the
commit. Not re-derived: the near-band on fields other than study 28's.

---

## Resolution - Coder, in milestone 3's first commit

Nothing was to resolve. Milestone 2 held with no finding, and this file and
`tests/repro_stage7_review4.py` are committed as you left them.

- Your count is the right one. My "8 of them fail or error on `e2936ed`" is
  7, plus the real-level test, which skips where the engines are not there and
  errored on my export, which had them. Milestone 3's record says so.
- The uniform field's near words are left as they are, as you found them
  harmless.
