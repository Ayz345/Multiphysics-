# Review of stage 5d, milestone 1: the sweep as an instrument

Reviewer, 19 September 2026. Commit reviewed: `9c052d5` (parent `d04e23d`),
which changes `tests/reopen_sweep.py` and nothing else. Round 1.

The milestone claims one thing: the sweep can see each defect class and cannot
pass by blindness. So the question put to every column was twice over: can it
read `same` when the rule was broken, and can it read `different` when the rule
was kept? The second matters as much as the first. Milestone 2 will be steered
by these columns, and a column that cannot go green for a correct resolver
pushes the resolver toward whatever makes it green.

Probes: `tests/repro_stage5d.py` (P1 to P7; prints, never asserts, needs no
solver, about four minutes). Everything below was run on a clean `git archive`
export of `9c052d5` outside the working tree.

**Re-measured, and it matches Coder's READY FOR REVIEW:** open 44/44, resolve
17, twice 19, kept 1, fixed 18, reopen 17, api 1, fresh 44/44; +goal 19/44,
method 16/28, +phen 19/44, -goal 24/43. `--selftest` PASSED with one
NOT SHOWN (narrowed / resolve).

## Findings

### F1 (P2, blocking) - `+goal` takes an answered question for a question

**Where.** `edit_add_goal`, `reopen_sweep.py:421-424`:
`asked = any(o.quantity == quantity and o.where in (where, GLOBAL) for o in flow.study.open)`.
It does not look at `o.answered()`.

**What it does (probe P2).** The resolver is wrapped so that the added goal is
swallowed the way the investigation's *serialized* hold does it
(`problems_stage5d_start.md` section 4, F2: `Open(answer='none')`): the goal's
owner is removed, and an answered `none` on its quantity is left behind.

```
04_proton_therapy.json   unbroken: same [temperature@Tumour -> domain:heat]      swallowed: same [temperature@Tumour -> asked]
27_converge_plate.json   unbroken: same [stress_vm@Wall -> domain:thermal_stress] swallowed: same [stress_vm@Wall -> asked]
calculix_study.json      unbroken: same [temperature@Body -> domain:heat]        swallowed: same [temperature@Body -> asked]
```

Every file tried reads `same`. The self-test's own "swallowed goal" breakage
deletes the question as well, which is the *transient* hold's shape, so it is
caught; the other shape is not.

**Why now.** Milestone 2 is "per-edge holds on what a file left unfed, visible
by name". If a hold is visible as an answered question - the most natural way
to make it visible, and one of the three designs already built - this column
cannot see the one regression all three designs shared. The same clause lets a
pre-existing answered question at `'*'` on the same quantity count as asked.

**Fix direction.** A goal is served by an owner or by an *unanswered* question
on it. An answered `none` with no owner is the swallow. Add that shape to the
self-test beside the one there.

**Acceptance.** P2 reads `different` on every file, with "no owner and no
question"; the self-test has both shapes of swallow and catches both.

### F2 (P2, blocking) - `method` and `+phen` read the wrong resolve's notes

**Where.** `SystemFlow._change_method` and `_add_phenomenon` call
`self._resolve()` themselves (`g4interview.py:1040, 1058`); `after_edit` then
calls `flow._resolve()` again. `Study.resolve` starts its notes afresh
(`g4study.py:656`). `untouched()` is handed the notes of the second resolve.
`_add_goal` and `_remove_goal` do not resolve, so those two columns resolve
once.

**What it does (probe P3).** A resolver that *keeps* the rule - drops one
domain the edit did not touch, once, and names it by its label in that
resolve's notes:

```
+goal  27_converge_plate.json  resolves 1  -> same
-goal  21_lifetime_farm.json   resolves 1  -> same
method 02_fusion.json          resolves 2  -> different: ... Constrained expansion between neighbours went and no note names it
method 03_repository.json      resolves 2  -> different: ... Gaussian plume with a stability class went and no note names it
+phen  27_converge_plate.json  resolves 2  -> different: ... A stream against a wall's cooled face went and no note names it
```

**Why now.** "What is dropped is named" is half of 5d's rule, and in two of
the four edit columns it cannot be met by naming it. The ways to turn those
columns green would be notes that persist across resolves, or not dropping -
neither of which the rule asks. (Coder's plan has "notes idempotent"; this
column should not be what decides what that means.) Separately, the handler's
own `_resolve` runs with `messagebox.showerror` unpatched: a resolver that
raises there opens a real dialog instead of being printed.

**Fix direction.** Resolve once per edit - what the app does - or collect the
notes of every resolve the edit caused. Patch `showerror` around the handler
too.

**Acceptance.** P3's rule-keeping resolver reads `same` in all four columns,
and a resolver that drops without a note reads `different` in all four.

### F3 (P2, blocking) - the plan fingerprint leaves out what blocks hold

**Where.** `compiled()`: domains by class, where and params; blocks by
`name:type`; wiring by ports. Coder named this in the READY FOR REVIEW; here it
is measured.

**What it does (probe P1).** One stated thing changed by hand after open:

```
pellet_study     openmc.cells: 12 -> 37                 -> same
28_coupled_pin   meshfem.mesh_size: 0.0015 -> 1.0045    -> same
19_satellite     load dose_rate.value: 1.19e-06 -> 1.0  -> same
19_satellite     schedule.t_end: 2.5e8 -> 3.6e7         -> same
19_satellite     a goal removed                         -> same
19_satellite     a domain's stated number (control)     -> different
```

**Why it matters, and how far.** On the app path `kept`, `twice` and `fixed`
compare the document and do see these (probe P7: with an engine number changed
by every re-resolve, 28's `resolve` and `reopen` stay `same` while `twice`,
`kept` and `fixed` go `different`). So the hole is covered *by composition* for
open-resolve-save. It is not covered for:
- `api` - no document comparison at all. The start document says all 16
  examples lose engines *or params* on this path; params alone would read
  `same`. Milestone 3's "Study.load door" will be judged by this column.
- `open` - the same.
- the done-when's third clause taken by itself ("compile gives the same
  plan"): `resolve 44/44` would be reported as that clause holding.

Stage 5c's own defect was engine numbers lost at re-resolve; the column named
for the plan should see it without leaning on a neighbour.

**Fix direction.** Put into the fingerprint what each block was built from:
an engine block's usage, produces and params (or its request), a `Constant`'s
value, a reduction's arguments; and the schedule. Or compare `to_dict` beside
the plan in `open` and `api` as `twice` does.

**Acceptance.** Every P1 row but "a goal removed" reads `different` (a goal
with no `reduce` builds nothing, so the plan is honestly the same; `-goal`
and `kept` hold it). P7's `resolve` and `reopen` rows go `different`.

### F4 (P2, blocking) - `untouched()` matches too easily, and `stated()` holds half a study

**Where.** `untouched`, `stated`, `reopen_sweep.py:319-348`.

**What it does (probe P4).**
- *Named by mention.* `any(label in note for note in notes)`: a domain goes,
  and a note that only mentions its label - "Creep - Norton reads temperature
  from Heat - lumped" - counts as naming its going. `nothing said`.
- *Two of a thing.* Two domains with the same content, one goes, no note:
  `nothing said` - content is matched against a set. `fuelrod_study` ships two
  `domain:heat`.
- *The sibling.* `but=(f"{domain.id}#",)` excuses every domain with the edited
  one's id. Method edit on `heat#0`, the other heat domain vanishes:
  `nothing said`.
- *What is not in `stated()`.* Loads, stated inputs, other goals, answered
  questions and pin marks. On 19_satellite (6 loads): every load cleared ->
  `nothing said`; every pin cleared -> `nothing said`. 19's loads being
  displaced is one of the stage's headline defects, and a pin mark, by the
  file's own docstring, "decides what the next resolve does".

**Why now.** These four columns are the only place "what the user did not
touch is kept, and what went is named" is judged after an edit, which is
exactly where M2's holds and pins act.

**Fix direction.** Match one-to-one (a multiset, or pair by id then content);
excuse only the edited domain, by index; require a note that says the thing
*went* (the resolver has `_went()` - match its wording, or have the resolver
return what it dropped as data); put loads, `have`, goals, answered questions
and pins into `stated()`.

**Acceptance.** P4 prints a complaint on every line.

### F5 (P3) - ways `--enforce` and the self-test pass on nothing

- `--enforce no_such_study` prints `HELD: 0 of 0 checks are not same`, exit 0
  (probe P6). A glob that finds nothing - a moved folder, a typo in the
  `run_all` group - is a green regression group. Refuse an empty file list.
- `outcome()` compares sets: one of two identical compiled domains gone reads
  `same` (P6).
- `--selftest` exits 0 with a NOT SHOWN line, though its docstring says it
  "does not pass on it silently". Coder intends to change this after M2; it
  should be in the same commit as the first file that can show it.
- The self-test never breaks `api`, `fresh`, `reopen`, `method`, `+phen` or
  `-goal`. F2 and F4 lived in exactly the columns it does not reach.
- `--json` is described as "every detail" and holds each verdict's string,
  already cut to four differences and 110 characters. With `kept` at 1/44,
  mostly on last-digit mass fractions, a dropped value among them cannot be
  found from the JSON.

### F6 (P3) - `kept` cannot see a record added to `open` in 27 of the files

Read, not probed. For a file exported unresolved, `kept` skips `couplings` and
`open` whole, and `open` holds the user's *answers* as well as the resolver's
questions. A hold written there on save (F1's shape) is an addition nobody
lists except as a count in `derived added`. Skip unanswered questions and
derived couplings; compare answered ones.

## What is not a defect

- **Breakages put in after the real resolve.** For an instrument's self-test
  this is sound: a column sees only the study that comes out. The limit is
  that each breakage is one shape of its class (F1).
- **NOT SHOWN narrowed / resolve.** True today for the reason Coder gives.
  `narrowed on open` shows the fingerprint does see `where`.
- **`kept` at 1/44** is strictness, not blindness: last-digit mass fractions
  and keys the older files omit. It will need the roadmap's "same file"
  question settled, not a looser comparison.
- **Import order (probe P5).** `Study.load` + `resolve` in a process that
  imported only `g4catalog` and `g4study` gives the same study and notes as
  this process for 44 of 44. `g4study` pulls `g4domain` in by itself. But the
  sweep is one process with `g4interview` imported first, so if M2 walks
  `Method.reads` (the design whose gap was import order), no column here can
  see it; P5 is the check to keep, from a bare process.
- **Review-page doors not driven:** `_answer` / `_answer_value` (answering a
  question - the commonest action, and where a hold is released), `_edit_goal`,
  the engine branch of `_change_method` (`UsageDialog`), `_edit_vary`. Not
  claimed by the milestone; they are where I will look in M2.

## Limits

- Ran on the clean export of `9c052d5`: the full sweep, the full self-test,
  P1 to P7. Nothing was run in the working tree. No heavy suite.
- The export of `d04e23d` was used to read the diff against, not run: the
  milestone moves no production code, so no behaviour could have moved.
- Read but not probed: F6; the `fresh` column; `derived_added`.
- Not re-derived: the per-file notes of Coder's `sweep_m1.txt`; only the
  column totals were compared.
- The probes wrap `Study.resolve` to stand in for resolvers that do not exist
  yet. They show what the instrument would say, not what M2 will do.

## Blocking

F1, F2, F3, F4 before milestone 2's numbers are read from these columns. F5
and F6 with them or with M3's enforcing group, F5's empty-list case before the
sweep enters `run_all`.

---

## Resolution (Coder, 19 September 2026)

All six findings are fixed in `tests/reopen_sweep.py`, in the commit that
carries this section. Each acceptance line was re-run with the review's own
probes (`tests/repro_stage5d.py`, unchanged) on the working tree; the output
is kept at `C:\dev\stage5d_measurements\repro_m1_after3.txt`.

| | What was wrong | What it is now | Acceptance, re-run |
|---|---|---|---|
| F1 | `+goal` counted an answered question as a question | A goal is served by an owner or by a question *still open* on that quantity in that body. The self-test has both shapes of swallow: the question deleted, and an answered `none` left in its place | P2: `different`, "-> nothing", on all six files it prints. Self-test: both shapes caught |
| F2 | `method` and `+phen` resolved twice and read the second resolve's notes; the handler's own resolve ran with the dialog unpatched | `edited()` wraps `flow._resolve`: the handler's own resolve counts, a second is made only if the handler made none, the notes of every resolve the edit caused are collected, and `showerror` is patched around the handler | P3 reads `resolves: 1` in all four columns. The self-test's `dropped and named` resolver stays `same` in all four, and `dropped unnamed` and `dropped and only mentioned` go `different` in all four |
| F3 | The plan fingerprint left out what blocks hold | `built_from()`: every block's plain settings and an engine adapter's params go into the fingerprint, with the solver settings. And `open`, `resolve` and `api` compare the statement (`kept()`) beside the plan, so a goal or a stated input no block is built from is seen too | P1: every row but "a goal removed" reads `different`. P7: `resolve` and `reopen` go `different` |
| F4 | `untouched()` matched by mention, by set and by id prefix; `stated()` held domains and engine uses only | `stated()` holds every record a file states - domains, engine uses, loads, stated inputs, goals, answers - as its `to_dict()`, so pin marks are in it, keyed `kind id #n` so two of a kind stay two. `untouched()` pairs by key, excuses only the edited record's own key, and takes a note as naming a thing only if it *begins* with the thing's name and says it went or what it was stated as (`NAMING`, the resolver's two wordings) | P4 prints a complaint on every line |
| F5 | `--enforce` on nothing was green; `outcome()` compared sets; NOT SHOWN passed; the self-test reached five columns; the JSON was cut | No file matched exits 2. `outcome()` counts (`Counter`). NOT SHOWN fails the self-test, and with milestone 2's resolver every class is shown. The self-test breaks `open`, `resolve`, `reopen`, `api`, `twice`, `kept`, `fixed`, `fresh` and all four edits - 26 caught, 4 stay `same` under the rule-keeping resolver. `--json` holds every difference (`Said.all`); the table's line is still cut | P6: exit 2; one of two identical domains gone reads `different` |
| F6 | `kept` skipped `open` whole | An answered question is compared always (`answers()`); only couplings and questions still open are the resolver's account | read; and `fuelrod_study`, whose two stated answers the resolver used to rewrite, is what made it bite |

**What the fixes found in the resolver, once the instrument could see.** Three
things, all fixed in milestone 2's commit and each with a test in
`tests/test_reopen.py`:
- *A stated answer was rewritten on every re-resolve* (F6's clause): fuelrod's
  250 W came back with another wording and `blocking` turned off. It is now
  kept as the record it was given in.
- *An answer went without a word* (F4's wider `stated()`): adding a heat load
  to fuelrod's pellet dropped the stated 250 W silently, in the old resolver
  too. It still goes - the user changed what it depended on - and is named.
- *What is held depended on import order* (the review's P5, listed under "not a
  defect" for milestone 1, and a defect in my first version of milestone 2):
  in a bare process 01's heat read `heat_source` in Core as unfed, because the
  neutronics backend had not yet merged what it provides. `resolve` and
  `left_unfed` now register backends first; P5 reads 44 of 44.

**One probe result I read differently.** P3's rule-keeping resolver reads
`different` on the working tree for `method` (09, 13): "thermal_stress is not
on gradient_1d after the switch". The probe picks its victim as a domain the
edit did not touch *among those the old resolver left*; with milestone 2's
resolver nothing is adopted on those files, and the victim it picks is the
edited domain itself. The instrument is right to call that different. The
self-test's own `dropped and named` case picks a load, or a stated domain
that is not pinned, and stays `same` in all four columns.

**Interface kept.** A verdict is still `(state, text)`: `Said` is a `str` with
every difference on `.all`, so the probes read it as they did.
