# Review of stage 6b, milestone 2, round 2 of 2

Reviewer, 22 September 2026. Commit reviewed: `1b2ad85` alone (parent
`c7f28de`, which is M3a and comes later with M3b) - the resolution of round 1
(`problems_stage6b_review5.md`, X1 to X3) and of M1b's second review (V1, V2).
This is milestone 2's last round.

Everything ran on clean `git archive` exports of `1b2ad85` and `c7f28de` in my
scratch folder, base Python, no `.venv-engines`: nothing in this commit
touches a solver path, so no solver ran and none is owed here (my solver-tier
re-measurement was on `a9447d7`, round 1). Nothing ran in the tree.

The probes are `tests/repro_stage6b_review6.py` (Y1-Y3); round 1's
`repro_stage6b_review5.py` (W1, W4) ran again on this commit.

**Verdict: does not hold.** X1, X2, X3, V1 and V2 are each resolved - measured
below. But the way X1 was resolved takes something else away: the results page
now offers almost no state to colour a body by, where it offered them before
and read them correctly (Y1, P2). It is round 2, so by the loop guard this
goes to Casper with both positions rather than to a third round.

| | P | Blocking | One line |
|---|---|---|---|
| Y1 | P2 | yes | mending the tint by dropping every state the short-name table cannot map costs 25 of the 27 studies their tint offers - C1-C6 on 01's core, the nuclide inventories on 03, the 20 node temperatures on 27's wall, `usage`, `soc`, `fade`, `fluence`, `latched` - all of which the page read from the body's own state before, correctly. The delimiting alone already stops the misfire: measured, `series_for('n', 'Rod')` is None and `series_for('C1', 'Core')` is `model:Core:C1` |

---

## Y1 - the tint list lost 25 of 27 studies' offers (P2)

**Where.** `g4interview._quantity_of`: a recorded state
(`model:<body>:<short>`) is now read as a quantity only if
`g4studytypes.STATE_NAMES` maps its short name (`T`, `dpa`, `n`); anything
else returns `(None, None)` and is not offered. `_tintable` is its only
reader, so the tint list is what changed.

**Reproduction (Y1, asking the page's own `_tintable` and the matcher the
page reads by, on both exports; every study that runs without engines):**

```
studies that lost an offer: 25 of 27; gained: 2 (neutron_power, on 15 and 19);
(offer, body) pairs that now read something else: 136
  01_msr        lost C1 C2 C3 C4 C5 C6 life loss n x   (all read model:Core:C1 ... model:Vessel:x before)
  03_repository lost Am241 Cs137 Np237 Sr90 Stable loss x
  04_proton_therapy lost D E W
  11_heart      lost h u          (the cells' gate and voltage)
  19_satellite  lost Ci Cv S fade fluence n soc throughput
  27_converge_plate lost T1 ... T20   (the wall's twenty node temperatures)
  ... 25 studies in all; in each, every lost offer was read from that body's
  own state before
```

**The misfire did not need them dropped.** On this commit, with the delimited
`series_for` in place, asked for the short names round 1 caught:

```
series_for('n', 'Core')   -> 'model:Core:n'        series_for('n', 'Rod')     -> None
series_for('a', 'Electrolyte') -> 'model:Electrolyte:a'  series_for('a', 'Anode') -> None
series_for('C1', 'Core')  -> 'model:Core:C1'       series_for('C1', 'Rod')    -> None
```

So the body's own state is still found exactly, and no other body's signal is
read for it. X1's acceptance - "W1 prints no pair where the page and the
study types differ; W4 prints no body coloured by another quantity's signal" -
is met by the delimiting alone.

**What is lost, exactly.** The tint only: `_tintable` is `_quantity_of`'s
one reader (checked), and the series list beside it still offers every
recorded signal, so a person can still plot `model:Core:C1`. What is gone is
colouring the bodies by it - which is how a person sees which body a number
belongs to, and these are the numbers the studies are about: a waste form's
nuclide inventory, a heart cell's gate and voltage, a blade's creep life used
up, the wall's twenty node temperatures. Nothing in the snapshots, the sweeps
or the suites covers the tint list, so nothing else would have caught it; the
records state the new rule ("a state is offered under the quantity it is")
but not what it costs.

**Fix direction.** `_quantity_of` maps a state through `STATE_NAMES` where it
can and otherwise returns the state under its own name - one line back. The
tint list then holds what it held (with `n` under `neutron_power`), and the
delimited matcher keeps every read right.

**Acceptance.** Y1 on the mended commit against `c7f28de`: no study loses an
offer, and the only moves are `n` read as `neutron_power`; W1 and W4 still
find nothing.

**Both positions, for Casper.** Coder's, as the commit's docstring puts it: a
short name offered as itself was then read on other bodies from whatever
recorded name ended in it, so only what can be mapped is offered. Mine: that
read was the undelimited matcher, which is gone; measured on this very
commit, offering the state's own name reads the body's own state and nothing
else. The cost of the stricter rule is 25 of 27 studies' tint offers.

---

## What holds - measured

**X1** - the page's copy is gone. One matcher is left in the app
(`g4studytypes.series_for`); the page has three call sites (the goal lines
`_goal_answer`, the series it pre-selects, the field tint), `g4studytypes` is
imported at module scope, and a test counts the source for the old pattern.
Round 1's probes, run again by me on this commit: W1 - 12,635 (quantity,
body) pairs over the 27 studies, "the page and the study types pick
differently in 0", and 0 of the files' own 105 goal bodies; W4 - no body
coloured by another quantity's signal in 01 or 07. X1 is resolved. (W4 also
prints 01_msr's tint list as 14 offers where it was 24 - which is Y1.)

**X2** - a goal on `mesh_deficit` whose meshing engine is asked after the
clock is refused at compile (Y2, wall_study, the engine's usage varied):

```
precompute  -> wired      per_step -> wired
post        -> refused: "... engine:meshfem:post, which meshes Lower, is asked 'post' -
               after the clock has started, if at all - so the goal is asked before its
               mesh exists and would read nothing. Ask the engine before the clock
               (precompute or per_step), or take the goal off."
on_trigger  -> refused, in the same words
```

The check reads a criterion's quantity as well as a goal's (read); no
criterion in the catalogue names `mesh_deficit`, so that half cannot be run
today - see the observation below.

**X3** - the records now say five printed decimals, 2.5e-14 at full
precision, and the route as the evidence, in ROADMAP's milestone-2 paragraph,
its stage-8 line and HANDOFF. Read; they match what I measured in round 1.

**V2** - `study_snapshot.compare` (Y3): two snapshots where a study failed
alike head "1 of 2 studies identical" and print `FAILED s: in both, ...`;
failed differently, failed only after, failed only before each print
`CHANGED` and are not counted; two that ran and match head "2 of 2".

**V1** - ROADMAP's stage 7 text now says the resolver puts that PID on every
body, that its question names the first body it claims, and that 134 of the
222 ask about a body that is not the goal's, with 02_fusion's example. Read.

**Nothing held moved** (my own runs, the exports of `1b2ad85` and
`c7f28de`, base Python):
- the study snapshot, `1b2ad85`'s own tool: 27 of 28 identical, no LOST, NEW,
  NaN or FAILED line; 28 ran on neither export and differs only in its error
  text, which names each export's folder;
- `tests/domain_snapshot.py`: 21 of 21 identical, largest relative difference
  0;
- `scenarios/export_studies.py` on a second export: the 28 study files byte
  for byte (`diff -rq`, exit 0);
- `tests/run_all.py`: 61 of 62 groups pass; `backend_connections` fails the
  two tests that need `.venv-engines`, as on every export;
- `tests/reopen_sweep.py --selftest`: SELF-TEST PASSED, 40 caught, none
  missed.

## An observation, not a defect

No criterion in the catalogue names `mesh_deficit`, so "published so a
criterion can name it" is today a goal's to name, and the compile's criterion
branch cannot be reached from the app. A criterion is an allowable with a
number and a source, and no one has a number for how much of a body's volume
a mesh may leave out - inventing one would be worse than leaving it to a
goal. Worth a line in the records rather than a criterion.

## Limits

- No solver ran: nothing in this commit touches a solver path. The solver
  tier, study 28 and the route (W5) were measured in round 1 on `a9447d7`.
- Y1 runs the 27 studies that run without engines; study 28's tint list is
  not in it.
- I read the app's page rather than driving it: `_tintable` and the matcher
  are called directly, with the result a run produced.
- The criterion half of X2's refusal was read, not run (no criterion names
  the quantity).

---

## Y1's resolution - Casper's decision, 23 September 2026

**Casper chose option 1: fix it now, inside stage 6b, as its own small commit,
with Reviewer verifying it inside the next M3 round as a named extra. No third
M2 round.** (Relayed by Gate. The loop guard had sent Y1 to FOR CASPER because
Gate had itself approved the line that caused it - "a state it cannot map is
not offered" - and so could not be the one to judge it.)

**What was wrong.** M2's first review, X1, found the results page reading goals
and its field tint through its own copy of the study's rule, and the copy had
been left behind when M2 tightened the rule: asked to tint by a state's short
name it coloured other bodies by whatever recorded name ended in those letters
(01's control rod by its position, 07's electrodes by moles of zirconia). The
mend deleted the copy - right - and ALSO stopped offering any state whose short
name `g4studytypes.STATE_NAMES` could not map to a quantity. That second half
was the over-correction: it cost 25 of the 27 studies their tint offers - a
repository's nuclides, a cell's C1 to C6, a plate's T1 to T20 - and bought
nothing, because what stops a short name being read on another body is the
DELIMITED match in `series_for`, which the same commit had already put right.

**The fix.** `g4interview._quantity_of` reads a state under the quantity it is
where `STATE_NAMES` knows its short name (`n` is `neutron_power`), and under
its own name otherwise. One line, and the docstring that says why. The
delimiting is untouched.

**Measured on the tree before the commit**, with this file's own probe
(`tests/repro_stage6b_review6.py Y1`) run on both trees and compared:

- **Y1 alone** - 41133c3's tree against the tree with the fix: studies that
  LOST an offer **0 of 28**; GAINED **25**; (offer, body) pairs that now read
  something else **0**. It gives 25 studies their offers back and moves nothing
  that was already being read.
- **Against `2a82afb`** (the pre-X1 baseline, what a person saw before the M2
  chain): **one rename**, counted as three losses and two gains. Studies 01, 15
  and 19 stop offering `n`; 15 and 19 start offering `neutron_power`; 01
  offered it already, from its port, so it gains nothing and simply stops
  offering the same series twice under two names. Nothing is lost: a state is
  offered under the name of the quantity it is, once. The mapping is held by
  `test_a_state_the_catalogue_names_is_offered_renamed_not_lost` -
  `model:Core:n` read as `neutron_power` on `Core`, and `C1` keeping its own
  name - and each of the ten pairs counted below, as it reads today, by
  `test_the_ten_pairs_y1_counted_read_as_they_were_counted` (review 8, B9).
- **The (offer, body) pairs, counted** (the two trees' tint lists,
  `stage6b_measurements/y1/tints_2a82afb.json` against `tints_tree_y1.json`;
  corrected after review 8, B9, which counted the same from Reviewer's own
  lists): **10 pairs differ. 8 of them existed before, and they are four
  misfires closing and four the rename.** The misfires: `n@Rod` was reading
  `model.position@Rod`, `n@Vessel` was reading `model.creep_life_fraction@Vessel`,
  and `a@Anode` and `a@Cathode` were reading `model.moles.Zirconia@...` - all
  four now read nothing. The rename: `n@Core`, `n@Die` and `n@Avionics` are no
  longer offered under `n`, and 01's `neutron_power@Core`, which was reading
  `model.neutron_power@Core`, now reads `model:Core:n` - two recorded names for
  one thing, measured rather than assumed: **289 samples each, largest
  difference exactly 0, the same series** (`stage6b_measurements/probe/
  same_series.py`). The other 2 are new pairs, `neutron_power@Die` and
  `neutron_power@Avionics` - the two gains. The rename is X1's change, in
  `1b2ad85`, not Y1's: the Y1-only comparison moves no pair at all.
- `tests/test_review_stage6b.py` 37 of 37, with the test rewritten to assert
  what is now true: a body's own states are offered (`C1`, `Am241`, `T20`,
  `soc`, `a`, `usage` on Core), `C1` reads nothing on Rod and `a` nothing on
  Anode - the delimited match, not a shorter list.

**What was run, and the measured reason for what was not.** The hard line for
this commit is the study snapshots, the 21 domain cases, the 28 exports, the
makers, `run_all`, the reopen sweep and its self-test - and, of the solver
tier's 30 checks, `tests/check_coupled_study.py` alone.

Why that one and not the other 29: `grep -l g4interview tests/check_*.py`
answers with exactly `tests/check_coupled_study.py`, which imports the module
and drives the app's own flow (`g4interview.SystemFlow`, line 95) to open, run
and save study 28 - so the results page is on its path. No other check imports
it. **That grep is the reason.** An earlier draft of this resolution said "no
check in the tier reads it", which was a belief about what the change touches
rather than a measurement, and it was wrong; Gate caught it. The rule it
leaves behind, for every future skip: say what was measured to justify the
skip, not what the change is believed to touch.
