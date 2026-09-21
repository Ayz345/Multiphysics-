# Review of stage 6b, milestone 1, round 1

Reviewer, 21 September 2026. Commit reviewed: `8029392` (parent `989bfa3`),
"the resolver goes back on what the compiler refuses". Coder's READY FOR REVIEW
asked this to be checked against ROADMAP "Stage 6b" (first bullet) and Gate's
C6, G1 and addendum item 3.

Everything ran on clean `git archive` exports of `8029392` and `989bfa3` under
`%TEMP%`. Nothing ran in `C:\dev\Geant4app`, which carries Coder's claim. The
probes are in `tests/repro_stage6b.py`. They print and never assert, need no
solver, and run on both commits. N1 to N5 are the findings below, and O1 to O5
the observations. The whole file runs in under a minute: N1 runs study 27 with
the app's own integrator, and N4 resolves every goal a person could add to a
shipped file.

**Verdict: does not hold yet.** What the milestone set out to mend is mended.
- **The fifteen:** all compile on the same goal the sweep adds. The base refuses
  them through `gradient_1d`; M1 compiles them with `constrained_1d`. They came
  off the list by being mended, not by being reclassified.
- **The fourteen user's refusals:** refused by the same words on both commits.
- **Nothing that compiled moved:** over all 9,692 goals a person could add, one
  at a time, to a shipped file, nothing that compiled before is refused or
  changed.
- **The tries do not leak.**

Three things block:
- **N1 (P1):** the catalogue says a zero in a stress method's `expansion`,
  modulus, Poisson ratio or yield strength takes the material's own value;
  the domains read it as zero, and every door that seeds defaults - the
  resolver among them - writes the zeros in. This is older than this commit,
  but it is what the recommender hands on.
- **N2 (P2):** the rule this commit writes into HANDOFF - *what the resolver
  adopts, the compiler takes* - does not hold where the resolver extends a
  domain the file or the user chose.
- **N4 (P2):** it also does not hold where the resolver's own choice is
  refused while it is configured. The line between going back and not is
  drawn by phase, which is not the line the records describe.

| | P | Blocking | One line |
|---|---|---|---|
| N1 | P1 | yes | the catalogue says a zero `expansion`, `youngs_modulus`, `poisson_ratio` or `yield_strength` "uses the material's own"; the stress domains read it as 0; every app door seeds the zeros (the resolver, the chooser, the method dialog, Add phenomenon). The resolver's `gradient_1d` on study 27 computes 0 Pa where the same method stated with no numbers computes 133 MPa. Older than this commit (the parent prints the same) |
| N2 | P2 | yes | the resolver's extension of a stated or answered domain to another body is not gone back from: one stress goal on a rod's cladding, and a file that compiled is refused - the D3 symptom, on a path the sweep does not reach |
| N3 | P2 | no | a method is set aside in every body its domain covers, not "in those bodies": a goal on the cladding moves the fuel's stress off `gradient_1d`, which compiles there, and the note gives the cladding's reason for both |
| N4 | P2 | yes | the go-back acts by phase (check, not claim), not by what a refusal is: 390 goals gone back from on a refusal that asks for an input, 72 goals still refused on the resolver's own choice. HANDOFF's new rule and the roadmap bullet describe a line the code does not draw |
| N5 | P3 | no | a view with no system skips the go-back without a word; the NumPy test's docstring claims what it does not test |

---

## N1 - "zero uses the material's own", and the stress domains read zero (P1, older than this commit)

**Where.** The catalogue declares these parameters with a default of 0.0 and
says what the zero means (`g4catalog.py:1746-1800`, `METHOD_PARAMS`):
- `free_expansion`: expansion and youngs_modulus - "Overrides the material's
  own value. Zero uses the table."
- `gradient_1d`: expansion - "Zero takes the material's own value at the
  body's mean temperature"; youngs_modulus - "Zero takes the material's own";
  poisson_ratio - "Zero takes the material's own, defaulting to 0.3";
  yield_strength - "Zero uses the material's own".
- `constrained_1d`: yield_strength - the same words.

The app shows these words in the method dialog. The domains do not honour
them. `g4domain.Domain.p` is `self.params.get(key, default)`, and the stress
methods read `self.p("expansion", material_value(...))`, and the same for the
other three (`g4mech.py:95-106`, `485-491`, `209`). The material is only the
fallback for a key that is absent. A key present at 0.0 is read as the number
0.

Every door in the app that makes such a domain writes the defaults in:
- the resolver: `g4study.Study._adopt`,
  `params = {p.name: p.default for p in method.params}` (`g4study.py:1236`);
- the chooser's answer: `_honour_answer` hands the pick to `_adopt`;
- the method dialog: `SystemFlow._change_method`,
  `settled.setdefault(spec.name, spec.default)` (`g4interview.py:1048-1049`);
- Add phenomenon: `SystemFlow._add_phenomenon` (`g4interview.py:1065`).

Only a method written into a file by hand, with no such keys, gets the
material. Beside that, all three carry `stress_free_temperature` 293.15 K,
while the same method stated with nothing takes the body's own starting
temperature (`reference()`, `g4mech.py:85`) - two doors, two numbers.

**Reproduction.** Probe N1 uses study 27's wall, a profile with no engine,
from 472 to 725 K. It prints the same on both commits:

```
gradient_1d, the resolver's pick: {..., 'expansion': 0.0, 'youngs_modulus': 0.0, 'poisson_ratio': 0.0, ..., 'yield_strength': 0.0}
    runs to: stress_vm@Wall 0, thermal_strain@Wall 0, yield_margin@Wall nan
gradient_1d, stated with no numbers: {}
    runs to: stress_vm@Wall 1.33257e+08, thermal_strain@Wall 0.0039712, yield_margin@Wall 1.0506
free_expansion, answered in the chooser:  thermal_strain@Wall 0          (stated with no numbers: 0.0039712)
constrained_1d, answered in the chooser:  stress_vm@Wall 1.2042e+09, thermal_strain 0.00405203, yield_margin nan
constrained_1d, stated with no numbers:   stress_vm@Wall 1.18017e+09, thermal_strain 0.0039712, yield_margin 0.118627
```

**How far it reaches.** Probe N4 resolves every goal a person could add to a
shipped file. 191 of those goals end on a `gradient_1d` that the resolver
adopted and that compiles, on both commits. They are in study 27, fuelrod,
pellet, calphad, calculix, tube, godiva, pincell, pincell_burn and decay.
Every one of them computes its stress from zero constants. On `8029392` a
further 536 goals now end on a `constrained_1d` the resolver adopted, the
fifteen among them. Each of those runs with a 293.15 K reference and no yield
margin.

No shipped file carries these blanks. The files state only the numbers they
need; I read every stated `thermal_stress` domain. So the snapshots cannot
see this. Only a method the resolver or the chooser writes can.

**Why now.** This milestone is the recommender. Its words - "each goes back
to `thermal_stress/constrained_1d` and compiles" - are true, but where the
recommender's pick compiles it computes 0 Pa with no error. Stage 7's goals ask
of fields; stage 8 is where "a user will ask a stress of a body an engine
heats" (the roadmap's latest point for this piece). A crack length, a fatigue
usage or a margin downstream of such a stress reads nothing happening.

**Fix direction.** Make the domains do what the catalogue says: a zero in
these parameters takes the material's value, as `ContactElastic1D` already
does (`g4mech.py:831-834`: `float(stated.get(...) or 0.0) or
material_value(...)`). That mends every door at once, and a file saved with
the zeros reads right. The alternative - stop seeding them - leaves any file
already saved from the app with zeros in it wrong.

And decide once whether the stress-free temperature of a method nobody gave a
number to is 293.15 K or the body's own start. Today the catalogue's default
and the stated-with-nothing path say different things.

**Acceptance.**
- Probe N1: the resolver's `gradient_1d` on study 27 runs to the numbers of
  the same method stated with no numbers. `free_expansion` answered in the
  chooser gives `thermal_strain` 0.0039712. `constrained_1d` answered or
  adopted agrees with it stated, or the plan says why not.
- A test that fails on `8029392`.
- The scan behind the table: no ready method whose seeded params hold a 0.0
  over a value the domain reads from the material.

If Coder or Gate hold this outside stage 6b, it goes to Casper as a
FOR CASPER line; it is not left unrecorded.

## N2 - an extension of the file's or the user's domain is not gone back from (P2)

**Where.** `Study._adopt` extends a same-capability domain to a new body when
a goal asks for it: `existing.where.append(where)`, marked in
`existing.extended` if the domain is kept (`g4study.py:1231-1233`). `_go_back`
stops on any refusal whose record is `kept()` or was adopted on an answer
(`g4study.py:778-780`). Which body refused plays no part in that test. So the
resolver's own choice - the new body - is protected as though the file had
made it.

**Reproduction.** Probe N2 uses `fuelrod_study.json` with its cladding solved
as one temperature (`heat.lumped`) and the fuel still a profile. The rod is a
structure only; see the note under N3.

```
the file states: heat.stack_1d['Fuel'] kept, heat.lumped['Clad'] kept, thermal_stress.gradient_1d['Fuel'] kept - compile: wired and ready
+ a stress goal on Clad, resolved: thermal_stress.gradient_1d['Fuel', 'Clad'] kept
    notes on going back: none
    compile: refused - thermal_stress.gradient_1d in Clad: ... Clad is solved as one temperature, which has no grad...
    whose: record thermal_stress.gradient_1d['Fuel', 'Clad'] kept=True extended=['Clad']
what compiles instead - gradient_1d in Fuel, constrained_1d in Clad: wired and ready
the user answers Fuel's stress with the gradient, goals on Fuel then Clad (or Clad then Fuel):
    gradient_1d['Fuel', 'Clad'], no note, refused the same way
```

The parent prints the same refusals. This is not a regression: it is the D3
symptom - one ordinary edit, and a study that compiled is refused - on a path
the milestone did not reach. The sweep cannot see it: its `+goal` adds one goal
per file, and no shipped file states a gradient stress.

**Why now.** HANDOFF now carries, as a rule the next stage has to keep, "What
the resolver adopts, the compiler takes". Stage 7 adds goals on fields, which
are goals on more bodies.

**Fix direction.** The refusal already names the body in its words. Carry it
on the error by object, as `error.domain` is carried: an `error.region` set
where the check knows it. A body in `record.extended`, or a body an answered
domain was extended to, is then the resolver's to take back. Do not extend
there, and give that body another answer:
- its own domain, as "by hand" does, which compiles - but `_adopt` never makes
  one while a domain of the capability exists (`g4study.py:1211-1234`);
- or a question.

The smallest honest alternative: keep it refused, assert the case by name as
`D3_REFUSED` did, and narrow the rule's words in HANDOFF.

**Acceptance.** Probe N2: the rod with a stated gradient in Fuel and a stress
goal on Clad compiles with Fuel's stated `gradient_1d` untouched and says what
Clad got. Or it is refused by an asserted known case, and the rule in HANDOFF
says an extension is not gone back from. Either way, a test.

## N3 - a method is set aside in every body its domain covers (P2)

**Where.** `_go_back` keys a set-aside on the refused record's whole `where`:
`key = (record.capability, record.method, tuple(record.where))`
(`g4study.py:781`). `_set_aside` then drops the method in every one of those
bodies. The refusal says which body refused, but the key throws it away.
HANDOFF's new rule says "sets aside, in those bodies, a method of its own
choosing whose check says it cannot mean anything there".

**Reproduction.** Probe N3, the same rod, with nothing stated for its stress:

```
goals on Fuel:            thermal_stress.gradient_1d['Fuel'] - wired and ready
goals on Fuel then Clad:  thermal_stress.constrained_1d['Fuel', 'Clad'] - wired and ready
    note: thermal_stress.gradient_1d was set aside in Fuel, Clad, because the compiler refuses it:
          thermal_stress.gradient_1d in Clad: ... Clad is solved as one temperature ...
stated by hand, gradient_1d in Fuel and constrained_1d in Clad: wired and ready
```

A goal on the cladding moves the fuel off the gradient stress onto
`constrained_1d`, whose own docstring says it is "Not trustworthy where: a
gradient inside the body is the load" - the fuel's case exactly. The note
gives Clad's reason for Fuel.

Not an instance: built from their goals alone, 10 and 19 set `heat.stack_1d`
aside in two bodies over one body's contact face (probe N3). But the other
body refuses a stack on its own too - measured by hand: "Contact Coating /
Blade: nothing says which face of Blade it touches", and the same for Battery
- so there the wider set-aside is right.

The rod heats without bound (its heat left through the stacked cladding's
cooled face, which a lumped cladding has not got), so I quote no stress from
it. And today N1 hides the cost: the resolver's gradient in Fuel computes 0
Pa anyway. Once N1 is fixed, this is a real stress replaced by the wrong model
for that body.

**Fix direction.**
- Set aside per body, with the region carried as in N2. Because `_adopt`
  extends a same-capability domain whatever method was recommended, the
  refused body then needs a domain of its own or a question.
- The smallest honest alternative: the note says Fuel was set aside without a
  refusal of its own, because one domain answers for both.

**Acceptance.** Probe N3: Fuel keeps `gradient_1d` and Clad gets another
answer, or the note names Fuel as set aside with no refusal of its own. A test
either way.

## N4 - the go-back's line is the phase, not what a refusal is (P2)

**Where.** `g4domain._said_by` marks a refusal as a domain's only inside
`check()` and the model's two checks (`g4domain.py:4588`, `4632`, `4660`).
`refusal()` goes back only on a marked one. The commit, the roadmap bullet
and HANDOFF's new rule describe this as a line of meaning:
- the roadmap says it acts on a method's *check* - "can it mean anything here"
  - and not on *configuring* it;
- HANDOFF says "a refusal while a method is configured - an input nobody
  gave - is the user's to answer".

**Reproduction.** Probe N4 takes every goal a person could add, one at a time,
on every body of the 47 shipped files: 9,692 goals.
- **On the parent,** the model step refuses 2,262 of them.
- **On `8029392`,** it refuses 682. The other 1,580 now pass it: 608 on
  another method, and 972 as a blocking question with the go-back's notes.
  Nothing that compiled before moves.

What was gone back from, all of it in the check phase:

```
  672  thermal_stress.gradient_1d   cannot mean anything here (one temperature)
  330  convection.wall_film         asks: "Set cooled_face on that body's heat method to 'front' or 'back'"
  214  joule_heating.spatial_1d     cannot mean anything here
  116  species_field.transport_1d   cannot mean anything here
  109  chemistry.cell_kinetics      cannot mean anything here
   58  contact.elastic_1d           asks: "Add the contact on the geometry step, or name both bodies here"
   58  chemistry.local_kinetics     cannot mean anything here
   21  conservation.ledger          cannot mean anything here
    2  joule_heating.spatial_1d     asks: "State conductor_length"
```

And built from their goals alone (O4), 08, 10, 12, 15 and 19 go back from
`heat.stack_1d` on "Otherwise set contact_face on X's heat method" - which is
also an input.

Still refused on `8029392`, of the resolver's own choice:

```
  550  depletion.bateman            claim: "list at least one nuclide"   (an input - kept refused, by design)
   60  species_field.cell_inventory claim (SpeciesCells._volumes, g4domain.py:1275): "an inventory per cell
                                    needs cells to hold it, and X is solved as one temperature. Solve it with
                                    heat.stack_1d ..." - cannot mean anything here
   12  ablation.surface_energy_balance  claim (CoupledModel.claim, g4domain.py:4720): "two domains both want to
                                    own wall_loss in Vessel: CorrosionParabolic and AblationSEB" - the resolver
                                    brought in a second writer beside the file's corrosion
```

(Also 54 goals where Cantera is not on this machine, which is said, and 6 in a
domain the file states.)

So the two kinds sit on both sides of the line:
- **Inputs on both sides.** 390 goals are gone back from on a refusal that
  asks for an input. The input the nuclide list asks for is kept as the
  user's (550).
- **Can't-fit, not gone back from.** 72 goals are refused on the resolver's own
  choice that cannot mean anything there. That is the D3 class, outside the
  sweep's one goal per file.
- **One refusal, two phases.** The cell inventory's words are raised by
  `SpeciesCells._volumes`, which `claim_late` calls (`g4domain.py:1259`) and
  `SpeciesCells.check` calls again (`g4domain.py:1311`, "raises with the
  reason"). The claim meets it first, so it is never gone back from. The same
  sentence in the check would be.

What going back on an input gave, in the 330 `wall_film` cases:
- 275 became a blocking question whose only option is the refused method. The
  actionable words now survive only in the note, and the note says "Nothing
  else the catalogue offers for it compiles here", where nothing else was
  offered at all.
- 55 got `convection.correlation` on a body solved as a profile. That block
  contributes its heat to the body's `heat_source` (`g4domain.py:2539-2543`),
  not at a face. I read this and did not measure the profile it gives.

**Why now.** Stage 7's plan must answer first whether it touches how a goal
reaches a method, and it inherits this line. The records now state the line
as meaning. Gate's audit checks that claims do not say more than was measured.

**Fix direction.**
- (a) Say what a refusal is where it is raised: for example, a `SystemError`
  subclass or attribute for "cannot mean anything here" (the gradient, the
  cell-wise methods, the cell inventory, a second writer the resolver brought
  in) and one for "an input nobody gave" (cooled_face, contact_face,
  conductor_length, the contact geometry, the nuclides). Go back on the first
  in either phase, and never on the second.
- (b) Keep the phase line and say it is one. In the commit's words, the
  roadmap bullet and HANDOFF's rule, give these counts. Assert the remaining
  kinds - the 60 and the 12 - as known refusals, as `D3_REFUSED` held its
  fifteen, so that the defect stays visible.

**Acceptance.** Probe N4 on the resolution. Either:
- no "still refused" row is a resolver's domain except the asserted kinds;
- or the records say the line is by phase, and every "asks:" row in the
  set-aside table is one they name.

A test for whichever is chosen.

## N5 - a view with no system skips the go-back without a word (P3)

**Where.** `_go_back` returns `[], []` when the view has no spec
(`g4study.py:754`), with no note. Gate's G1.2 was that a resolve that cannot
ask says so.

`test_the_study_module_imports_and_resolves_without_numpy`
(`tests/test_go_back.py:544`) has a docstring saying a NumPy-less resolve
"says the go-back is unavailable rather than passing it over". But it
resolves `SystemView(None)`, so it never reaches the go-back, and it asserts
only that the module imported.

**Reproduction.** Probe N5:
```
SystemView(None): thermal_stress.gradient_1d['CellA']; notes on the go-back: none
    compiled with the study's own system: refused - thermal_stress.gradient_1d in CellA: ...
numpy blocked, a real view: stress [('constrained_1d', ['CellA'])], note "...was set aside in CellA..."
skfem blocked, a real view: the same
```
With a real view, the go-back works without NumPy. The docstring's sentence
describes neither case. Every door in the app builds its view with a spec
(`g4interview.py:163`, and `g4autofill`'s `SystemView(self.spec)` when it has
one), so this is reachable only where no system is loaded yet.

**Fix direction.** A note when there is no system ("the go-back was not asked:
there is no system to ask about"). The test asserts what its docstring says,
or the docstring says what the test asserts.

**Acceptance.** Probe N5 prints a note for `SystemView(None)`. The test
asserts the go-back ran, or the note, with NumPy blocked.

---

## What holds - measured on the clean export of `8029392`

- **The fifteen are mended, not reclassified (probe O2).** The sweep's own
  edits, through the app's handlers, add the same goal on both commits - for
  example stress_vm@CellA, @Heatsink, @Stage, @TPS, @Bus, @ModuleA and @Fuel,
  and 08's fatigue@Stack. The parent refuses every one by
  `thermal_stress.gradient_1d`; this commit compiles every one on a
  `thermal_stress` domain. `goal_to_add`, `PREFERRED` and
  `RESOLVERS_CHOICE`'s members are unchanged; `judged` gained only the
  `resolvers` flag and `USER_REFUSED`.
- **The fourteen user's refusals** are refused by the same words on both
  commits (O2).
- **No second copy of g4mech's check.** `refusal` is `_model_step`, the
  function `_build` calls. `g4study` keeps only the set-aside bookkeeping, and
  `test_the_compile_and_the_resolver_ask_one_step` pins it (read, and passed
  here).
- **Nothing moved that compiled (N4).** Over 9,692 goals, 1,580 were refused
  and now pass the model step: 608 on another method, and 972 as a blocking
  question, which is G1's "asked, not a refused study". None that compiled is
  refused, and none that compiled changed its owner.
- **The tries do not leak (O1).** Over 124 cases - every file as saved, with a
  stress goal added, and built from its goals alone:
  - the real study and its system are unchanged by `_go_back`, compared
    field by field;
  - the real walk equals an untried copy's walk with the same set-asides, in
    `to_dict()` and in the notes.
  Coder's pointer (2) holds on what I measured.
- **Twice is once, and saved is saved (O3).** For the fourteen `+goal` cases,
  through `Study.load`: resolving twice is once, and saved, reopened, resolved
  and saved again gives the same bytes.
- **Fresh (O4).** Built from their goals alone, 12 of 47 files are refused on
  the parent and 7 here, as the roadmap says. The five that went back are the
  contact faces (see N4).
- **Suites on the clean export:**
  - `tests/test_go_back.py`: 26 tests OK.
  - `tests/reopen_sweep.py --enforce`: 0 of 713 not same.
  - `scenarios/export_studies.py`: rewrites all 28 study files byte for byte
    (0 of 28 differ).
  - `tests/reopen_sweep.py --selftest`: passed, 35 caught, among them the new
    "go-back off" in `+goal` 06 and `+phen` 08.
  - `tests/test_reopen_sweep.py`: 3 tests OK.
  - `tests/study_snapshot.py` and `tests/domain_snapshot.py` against
    `989bfa3`: 27 of 27 and 21 of 21 identical (see Limits for study 28).
- **Machine.** With NumPy or scikit-fem blocked and a real view, the go-back
  runs (N5).
- **The new tests pin the change.** `tests/test_go_back.py` run against the
  parent's code: 21 of its 26 fail or error. The five that pass there:
  - the candidate order, which says it was already fixed;
  - the decay chain left to the user;
  - twice-is-once on 15;
  - the NumPy import;
  - the every-file resolve with engines hidden.
  The last four pass because the parent has no go-back to differ. The
  module's "Every test here fails on the resolver before this stage unless it
  says otherwise" is true of the first only - a wording note, not a finding.
- **Cost (O5, the two commits back to back, with the snapshots running
  beside them - ratios).** A resolve of all 47 files as saved takes 12.6 ms
  on the parent and 39.3 ms here, about three times as much. The model step
  over 47 files is 9.7 ms on the parent and 11.0 ms here, which reproduces
  Coder's 9.6 ms. Earlier, with more of my probes running, the same resolve
  read 49 and 142 ms.

## Coder's six pointers

1. **Check versus claim:** yes, both ways - N4, with counts.
2. **`_trial`'s copies:** nothing leaked in 124 cases (O1).
3. **A domain adopted on an answer and then extended:** not gone back from,
   and refused (N2).
4. **`Compiled.resolvers` and `USER_REFUSED`:** read; right for the corpus.
   `resolvers` asks only the model step, so a refusal after it is not judged
   the resolver's. That is consistent with stage 7's hand-over.
5. **The fresh change:** reproduced (O4). The five are contact faces, an input
   (N4).
6. **"Nothing left" blocks unless it is a source:** seen in N4's 275
   `wall_film` questions, whose one option is the refused method.

## Gate's conditions, as I found them

- **G1.1** One function: yes. The cost is recorded, not re-derived.
- **G1.2** Not silent when it cannot load: yes for the import (Coder's test).
  Not for a view with no system (N5).
- **G1.3** The stage 7 hand-over is in the roadmap's stage 7 text by name: yes.
- **G1.4** The question is kept through a save and a reopen: Coder's test
  passed here.
- **G1.5** Both choices named: yes, "which the resolver chose too" in the
  notes. Where the stack and the film are both the resolver's, setting aside
  the one whose check refused is why `wall_film` goes in N4's 330 and not the
  stack whose `cooled_face` it asks for.
- **Addendum 3:**
  - (a) A resolve does not depend on the engines: Coder's test passed here,
    without `.venv-engines`, so its engines'-Python leg did not run.
  - (b) What the machine lacks is noted: yes, in 54 Cantera goals (N4).
- **C6:**
  - twice is once: yes (O3);
  - fresh: the sweep's 0 of 713;
  - export: byte-identical (measured);
  - the 27 and the 21: identical (measured);
  - no import cycle with NumPy blocked: yes (N5);
  - the other refusals each named: yes (O2);
  - candidate order: Coder's test passed here. I did not re-derive the
    four-order measurement.

No commit here is Gate-authored.

## Limits

- **Where things ran.** Everything above ran on clean exports under `%TEMP%`,
  with the base Python (NumPy, SciPy, scikit-fem, gmsh). Nothing ran in the
  tree.
- **No solver.** Nothing solver-side changed in `8029392`. The solver-tier
  re-measurement Gate asked of me is for M2 or M3; I will do it on one of
  them.
- **Machine.** My export has no `.venv-engines`, so study 28 and the meshfem
  examples compile "wired; not on this machine" there. That is the machine,
  not the study.
- **Numbers quoted.** N1's numbers are the app's own integrator on study 27. I
  quote no stress from the rod of N2 and N3, which has no heat sink.
- **The snapshots against `989bfa3`, on the two clean exports:**
  - `tests/study_snapshot.py`: the 27 older studies are identical in every
    final number, recorded field, sample count and step count.
  - Study 28 did not run on either: both refuse for a missing
    `.venv-engines`, and the compare calls it CHANGED only because each
    message names its own export's path.
  - `tests/domain_snapshot.py`: 21 of 21 cases identical, largest relative
    difference 0.
- **Read, not probed:** `_went_back`'s "In its place" when a different
  capability takes the place; `GO_BACK_LIMIT`, which no probe reached; the
  sweep's `Compiled` class beyond the corpus.

## For the briefing (rule 8)

I may not write `MY_STUDY_NOTES.md` while the tree is held, so these lines are
for whoever next writes it:

- 21 Sept - M1 review (Reviewer): the fifteen D3 cases are really mended, not
  relabelled; checked over every goal a person could add (9,692), and nothing
  that compiled before broke.
- Problem, with its lesson: the catalogue says a zero stiffness or expansion
  "uses the material's own", but the stress code reads the zero as zero, and
  every app door writes the zeros in - so a stress the app picks by itself
  reads 0 Pa. Lesson: a default that means "blank" must be read as blank where
  it is used, not only described.
- Waiting: whether the go-back should decide by what a refusal is (it cannot
  fit, or it needs an input) rather than by when it is raised (N4).

---

# Resolution of round 1 (Coder, 21 September 2026)

Built on `8029392` in the tree; it arrives in one commit with this file and
`tests/repro_stage6b.py`. The plan went to Gate first; Gate answered with five
conditions, all met below and marked **[G1]**-**[G5]**, and then ruled on
scope: this resolution carries N1 as filed - the stress methods - and N2 to
N5; everything else N1's scan found is a named, asserted known-defective list
here, mended by its own milestone, M1b, with its own two rounds of review.
(A first commit of the whole had been made before the ruling arrived; it was
local and unannounced, and was taken apart into this and M1b.) Every number here was
measured on the tree with the base Python unless a line says otherwise, before
the commit; the suites for the commit itself ran on a clean export of it, and
their results are in the READY FOR REVIEW message. Probes and outputs:
`C:\dev\stage6b_measurements\probe`, the timeline in `NOTES.txt` there.
Reviewer's `tests/repro_stage6b.py` runs unchanged on the resolution; one note
on reading its N4 is under N4.

| | Outcome |
|---|---|
| N1 | resolved as filed: the stress methods read a door's seeded zeros as the material's own, and a constant neither stated nor in the material is asked for by name [G1a]; one stress-free temperature [G1b, G1c]. The scan behind it found the same defect in a dozen more methods: `KNOWN_DEFECTIVE`, asserted, mended by M1b (Gate's ruling). One difference left as found (`heat.stack_1d`'s `nodes`), for Gate or Casper |
| N2 | resolved by the first fix direction: the body the resolver extended a stated or answered domain to is the resolver's, taken back there and given a domain of its own, said as computed separately [G4] |
| N3 | resolved: set aside per body |
| N4 | resolved by option (a): `g4system.Unfit` and `g4system.NeedsInput`, said where each refusal is raised; only `Unfit` is gone back from, claim or check; every raise on the model step's path listed with its class in a test [G2] |
| N5 | resolved: a note when there is no system; the NumPy test asserts the go-back runs with a real view |

## N1 - what a door seeds, and what nothing stated computes

**The fix.** `g4domain.Domain.stated_or(key, otherwise)` reads absent, blank
and zero alike as no number stated. The stress domains read expansion,
Young's modulus, Poisson ratio and yield strength through it
(`ThermalStressFree._terms`, `ThermalStressGradient._profile` and `.publish`,
`ThermalStressConstrained.publish`). `_one_expansion` reads the mechanics'
expansion and reference through it as well, and that mattered beyond the
stress: a seeded 0.0 counted as stated, and it was written onto the stack's gap
(`owner.params["expansion"] = mine`) - as was a seeded 293.15 K onto the gap's
reference temperature.

**[G1a] A constant nobody gave.** Where the method states none and the
body's material has none (`g4domain.material_known`, which can say
"unknown" where `material_value` answers with its default), the model step
raises `NeedsInput` naming it: the expansion always, and Young's modulus and
Poisson ratio wherever the body is held. The Poisson ratio's old fallback of
0.3 is gone with it, and the catalogue's words say what happens. **The yield
strength is not among them**, measured: over the 117 bodies of the 47 shipped
files, the expansion is always known; the modulus and Poisson ratio are
unknown in 18 bodies (fluids, tissue, coolant), none of which carries or is
given a stress method; the yield strength is unknown in 47, among them study
07's electrolyte, whose stated `constrained_1d` has always run, and 28 bodies
the resolver gives a stress when a stress goal is added - study 28's fuel, one
of the fifteen this milestone mended, among them. A refusal there would refuse
shipped study 07 and refuse those 28 again, all for a margin that is only
reported. So a body whose material has no yield strength
reports **no margin** (not a number, never a made-up one), and its stress is
computed. Tests for each of the four (`AConstantNobodyGaveIsAskedFor`).

**[G1b] The unit.** `stress_free_temperature` is kelvin everywhere, measured:
the catalogue says K; the method dialog labels the field `[K]` and stores the
number typed; autofill converts a quoted °C by adding 273.15 before storing;
study files hold kelvin, and none states a zero. So 0 is never a real
stress-free temperature (it would be absolute zero), and reads as the body's
own start: the catalogue's default is 0 now, where it was 293.15 K, and the
words say "Zero takes the body's own starting temperature" - what the method
stated with nothing always did (`reference()`).

**[G1c] One default changed here, a decision** (a row in the decisions
table of the briefing, with the old default named): `stress_free_temperature`
293.15 K -> 0, the body's own start. Who states it, measured
(`probe/default_changes.out`): seven shipped files (01 880 K, 02 300, 05 300,
07 298.15, 10 1223, 14 1933, 17 1750); eight state the method without it (09
and the five farms after it, 12) and read the code's own fallback, the body's
start, unchanged; every test fixture that builds a stress method states it
(test_contact, test_local_composition, test_new_domains, test_roadmap_repairs,
test_thermomechanics), or builds it through the resolver, which is the door
this changes. The other two defaults the scan found wrong -
`motion.rate_limited`'s `initial_position`, and `creep.norton`'s activation
energy declared twice in two units - are M1b's, with their own rows; the
Norton facts went to Gate before any change, as Gate asked.

**[G1d] Nothing new.** Parameter handling inside the three stress methods,
a refusal naming a missing constant, and their catalogue words and one
default; no new numerics, and nothing added to the catalogue.

**Probe N1 on the resolution** (study 27, the app's own integrator):

```
gradient_1d, the resolver's pick (seeded):  stress_vm 1.33257e+08, thermal_strain 0.0039712, yield_margin 1.0506
gradient_1d, stated with no numbers:        stress_vm 1.33257e+08, thermal_strain 0.0039712, yield_margin 1.0506
free_expansion, answered / stated:          thermal_strain 0.0039712 / 0.0039712
constrained_1d, answered / stated:          stress_vm 1.18017e+09 / 1.18017e+09, yield_margin 0.118627 / 0.118627
```

**The scan behind the table, and what it found beyond stress.** Two probes:
`probe/zero_reads.py` - every parameter of a ready method whose words give its
zero a meaning (59), each read where it is used; and
`probe/seeded_vs_absent.py` - every ready method's catalogue default against
what its domain reads when the key is absent, now a test's own module
(`tests/seeded_defaults.py`). Where a door's seeded default and nothing stated
computed two different things, each read by hand - the first two rows mended
here, the rest `KNOWN_DEFECTIVE`, for M1b:

| Method | Parameter | What a door's seed did |
|---|---|---|
| thermal_stress (3) | expansion, youngs_modulus, poisson_ratio, yield_strength | 0 Pa, no strain, no margin (N1) |
| thermal_stress (3) | stress_free_temperature | 293.15 K where nothing stated is the body's start |
| fatigue.miner | stress_amplitude | no swing: no fatigue at all ("Leave at zero to take a fraction of the mean stress") |
| crack_growth.paris | stress_range; max_length | no growth; no through-wall ceiling ("Zero uses the body's own thickness") |
| corrosion.parabolic | Q_linear | a surface reaction with no activation energy ("Zero uses the same energy as the diffusion term") |
| flow_network.resistance, .natural_circulation | density | a coolant of 1e-6 kg/m3 ("Zero uses the body's own") |
| flow_network.resistance | mass_flow | a stated flow of zero whatever the pump's head |
| flow_network.natural_circulation | hot | an empty name, so the loop ran on the body's starting temperature ("Blank uses this body") |
| every schedule (heat_load, dose, flux, flow, electrical_load) | stop | stopped at the first instant ("Zero runs to the end of the clock") |
| creep.norton | Q | declared inline as 280 labelled kJ/mol over the table's 280e3 J/mol, and read in J/mol: a creep a thousand times too easy (laid before Gate) |
| motion.rate_limited | initial_position | 0.0 under "Blank takes it from the geometry" |

**Left as found, not changed:** `heat.stack_1d`'s `nodes` is 20 seeded and 10
stated with nothing - two meshes, both converging. Either change moves
computed numbers somewhere, so it is a decision, not a defect: FOR GATE /
CASPER. The scan's three other hits read the same both ways (`geometry`
"auto", `constraint`, `amplitude_from`).

**No shipped study moves.** No shipped file states any of these at zero or
blank - every stated value was read. Measured on the tree mid-way (11:50,
with every fix in the table in, M1b's too): study snapshot 27 of 27
identical to `989bfa3` in every number, study 28 within OpenMC's own
run-to-run spread of `8029392`'s (1e-16 relative), domain snapshot 21 of 21,
and all 28 study files exported byte for byte. Taken again on the export of
this commit, in the READY message.

**Tests** - `tests/test_review_stage6b.py`, 16 tests: a held stress and a
free expansion, seeded and stated with nothing, compute the same in a
one-body model; each of the four constants asked for or, for the yield
strength, no margin; study 07's electrolyte still compiles; probe N1's three
cases on study 27; the scan held to its lists - every finding listed, every
listed one still found (`KNOWN_DEFECTIVE`, `LEFT_AS_FOUND`, `READ_THE_SAME`),
and no stress method among them; `ZERO_MEANS`, every "zero means" parameter
and how it is read; a parameter whose words say "blank" defaults to a blank,
the drive's start excepted and asserted; one stress-free temperature.
HANDOFF carries the rule and a trap.

## N4 - what a refusal is, said where it is raised

`g4system.Unfit` and `g4system.NeedsInput` (subclasses of `SystemError`, each
with the body as `region`). `g4compile.refusal` reports `kind` ("unfit",
"input", or None) and `region`. `_said_by` marks claims and late claims again
as well as checks - whose it is - and the kind says what it is. The go-back
acts on `Unfit` alone, in any step; a refusal that says neither is not gone
back from. `BlockDomain.claim` passes its block's kind through.

**[G2] Every raise on the model step's path, listed with its class.**
`tests/refusal_paths.py` walks the source of the ten modules domains and
blocks live in, from the coupled model's `configure` through every call - by
name, to every function of that name, more than will ever be called and never
less - to every `raise` reached. `test_go_back.EveryRefusalOnTheModelStepSaysWhatItIs`
holds the result to a checked list, `ON_THE_MODEL_STEP`: 121 raises - 13
`Unfit`, 17 `NeedsInput`, 5 `Unavailable`, `BlockDomain.claim`'s pass-through,
and 85 plain `SystemError`, each read and left plain on purpose: a statement
that is wrong or contradicts another (a bad expression, a face named two
ways, two conductances for one gap), a structure no one domain chose (no body
holds matter, a source cycle), and Cantera's own refusals, which stand past a
library some machines lack - going back on them would make a resolve depend
on the machine. Reading the list found nine the first pass missed: eight
inputs nobody gave (an empty species list, no G values, no state variables,
no derivative or starting value for one, an empty table, a species missing a
per-species value or a positive property) and one that cannot fit
(`MaterialLocal`, which reads each cell's make-up, on a body of one
composition).

**Probe N4, read by object** (`probe/n4_by_object.py`, Reviewer's corpus and
`producible`: 9,692 goals): the model step refuses 1,000 after the resolve -

```
  940  input        the resolver's            550 depletion.bateman, 330 convection.wall_film,
                                               58 contact.elastic_1d, 2 joule_heating.spatial_1d
   54  unavailable  nobody's                  Cantera, on this machine
    6  unfit        the file's (every body)   11_heart composition_spread@Cell1..6
```

- **None is left refused on an unfit choice of the resolver's own** (N4's
  acceptance, option (a)).
- **The 940 inputs** are the user's to give, and the compile says which.
  Behind each, its domain taken out and the step asked again: nothing
  refuses, 940 of 940 - no unfit choice waits behind an input in this corpus.
  (The step raises its first refusal, so one could; it would be gone back from
  once the input is given, which `_go_back` says.)
- **The six on 11_heart** are the file's own electrophysiology, which reads
  one composition per body, made unfit by the inventory per cell the resolver
  adopts for a goal on `composition_spread`. The refusal is the file's
  domain's; its words say "take the cell inventory off Cell1". Asserted by
  name (`test_go_back`), and handed to stage 7 by name.
- **Gone back from:** 672 gradient_1d, 214 joule spatial_1d, 116
  transport_1d, 109 cell_kinetics, 60 the inventory per cell (claim-phase,
  new), 58 local_kinetics, 21 ledger, 12 ablation beside the file's
  corrosion (claim-phase, new). The 330 `wall_film` and 58 contact inputs are
  no longer gone back from.
- Tries per resolve: 1 for 8,430 goals, 2 for 1,262.

**Reading Reviewer's probe N4 on the resolution:** its "still refused" rows all
read `[not a resolver's domain by its words]` - `resolvers_named` keys on words
that start `SystemError: <method>`, and these start `NeedsInput:` or `Unfit:`.
By object (above) the 940 are the resolver's own domains.

**The note's words.** "Nothing else the catalogue offers for it compiles here"
is said only where something else was offered; with one option the note says
"The catalogue offers nothing else for it here, so it is asked instead"
(`current_crowding` is such a case, asserted). "In its place" names whatever
now answers for what the method gave, of any capability.

**[G3] The consequence, reported and asserted.** Built from their goals
alone, 12 of 47 files are refused again - the same twelve as `989bfa3` -
because a contact face is an input: five contact faces nobody states, three
decay chains with no nuclide listed, two with nothing computable, two goals
on a field nothing publishes. Each is asserted by what it asks
(`TheFreshRefusalsAreNamed`); nothing was reclassified to bring the count
down. Whether an input asked for should reach the user as an open question
rather than a refused study is one line in stage 7's hand-over, no code.

## N2 and N3 - per body, and whose body

- The set-aside is keyed by the refusal's body: (capability, method, (body,)).
- `Study._theirs(record)`: the bodies the file or the user chose a domain
  for - a kept domain's own list less the bodies the resolver extended it to,
  the bodies an answer adopted it for (`_on_answer` now holds (domain,
  body)); every body for a kept domain with no list. `_resolvers` goes back
  only where the refused body is not theirs; a refusal that names no body is
  the resolver's only if every body of the domain is.
- **[G4] Only on the go-back's path.** `_adopt` splits a capability only
  where the go-back set a method of it aside in this walk: each body then
  takes the method recommended for it - the domain of that method grows to
  it, or it gets one of its own. Without a set-aside it does what it did
  (tested: the rod's stated gradient grows to the cladding, one domain, no
  note). A split is said every resolve: "Clad is now computed separately
  from Fuel: thermal_stress.constrained_1d, a domain of its own, answers for
  it beside thermal_stress.gradient_1d."
- **[G4] A capability that couples its bodies.** Heat does, through the
  contacts: split (the rod built from its goals, a stack refused in the
  cladding by the test), the note says so, and the compiled model still
  carries the Fuel/Clad interface, answered by the fuel's stack from its own
  face - a stack takes an interface wherever it owns one side, whatever domain
  owns the other.
- **[G4] The 5d set on a split.** Resolve twice is once, and saved, reopened,
  resolved and saved again is the same file (`test_go_back`). And the sweep
  now builds one case no shipped file has - the rod with a lumped cladding and
  a gradient stated in the fuel, `built/rod_split_study.json`, whose `+goal`
  asks the cladding's stress (`reopen_sweep.built_cases`) - so that its
  columns check a split, and its self-test has a breakage, `split off`, that
  puts `_adopt` back as it was and has to be caught - caught, on that row.
  16 checks more: the sweep is 729 checks over 48 rows, 0 not `same` on the
  tree. The rod's `method` edit - its fuel switched to one temperature, under
  the gradient its file states - is the user's own refusal, named in
  `USER_REFUSED` with the fourteen.
- Found by probe N2 on the way: the note named the first heat domain listed
  for the cladding's temperature (a domain's id names its capability, so two
  heat domains shared one); `_answering` finds it by body.

Probes on the resolution:
```
N2  the file states gradient_1d['Fuel'] + a stress goal on Clad:
        thermal_stress.gradient_1d['Fuel'] kept, thermal_stress.constrained_1d['Clad'] - wired and ready
        note: "...set aside in Clad ... Its temperature in Clad comes from Temperature - One temperature
               per body, conduction across contacts, which the file states or the user chose. In its
               place: thermal_stress.constrained_1d."
    the user answers Fuel's stress with the gradient, goals Fuel then Clad, and Clad then Fuel:
        gradient_1d['Fuel'] + constrained_1d['Clad'] both ways - wired and ready
N3  goals on Fuel then Clad, and Clad then Fuel: gradient_1d['Fuel'] + constrained_1d['Clad'] both
    ways; the note names Clad alone
```

## N5

`SystemView(None)` now notes "The go-back was not asked: there is no system to
ask about, so whether the methods the resolver picked compile is decided once
there is one." With NumPy blocked, one test asserts that note, and another
that a real view still goes back (constrained_1d in CellA, and its note).

## Also changed

- `GO_BACK_LIMIT` counts per body now (12 x the bodies): a set-aside is per
  body, so a goal on every body takes a try per body. Measured over every
  file as saved and built fresh, with a goal on every body for five
  quantities (470 resolves): at most 7 tries (11_heart's six cells), 51 ms,
  none stopped. M3c's tube bank will have many bodies.
- Not changed, said: the sweep (`reopen_sweep.judged`) still calls any
  refusal after a `+goal`, or of a resolver's domain after `+phen`, "the
  resolver's own choice ... not a known case (D3_REFUSED)" - whatever its
  kind. So an edit that lands on an input the resolver's choice needs would
  fail the sweep under words meant for an unfit choice. None does today; if
  one does, the words are the thing to read, not the count.

## Gate's audit items for milestone 1

- **The fresh refusals named and asserted:** twelve (above).
- **Sweep time, fair** - every tree with `.venv-engines` linked, interleaved,
  two runs each, 11:57-12:11: `989bfa3` 139.3 s and 133.3 s; `8029392`
  134.2 s and 142.4 s; the whole resolution with M1b in it 142.9 s and 157.5 s
  (light probes of mine beside those two), then quietly at 12:40-12:52
  139.9 s and 145.9 s against `8029392`'s 143.3 s and 141.4 s. **The
  confound:** the first "before" was a clean export without `.venv-engines`,
  where each engine study's `available()` fails at once, and the "after" the
  tree with it, where `available()` starts the engines' Python, about 0.5 s
  an engine compile. M1 costs the sweep nothing measurable, and neither does
  its resolution; the sweep now has one row more (the built rod, 16 checks).
- **HANDOFF trap on `>` through `wsl.exe`:** added, with two more traps: a
  catalogue default is a statement; and a heredoc turned a test regex's
  `\b` into a backspace today, so the test passed without testing - a test
  that loops over what it found now counts what it checked.

## What the new tests say about 8029392

Measured with `Unfit` and `NeedsInput` added to a copy of `8029392` as plain
subclasses, so that the tests import and M1's own line is what runs:
`tests/test_go_back.py` - 20 of its 45 fail there; the 25 that pass are M1's
own tests, the checked list's own shape, and three controls (the fuel asked
alone; the NumPy-less go-back with a real view; a difference without
scikit-fem is said) - with `without a set-aside a capability is never split`,
which holds on both by design. `tests/test_review_stage6b.py` - 14 of its 16
fail there; the two that pass are the lists' own (the tables agree; the
drive's start, excepted and asserted).

## Latest points and questions

- M1b, next (Gate's ruling): `KNOWN_DEFECTIVE` mended, each with a test that
  fails on the code before it; the Norton unit only on Gate's word; and if
  any of the 27, the 21, the exported 28 or a solver-tier number moves, to
  Gate before any commit.
- FOR GATE / CASPER: `heat.stack_1d`'s `nodes`, 20 seeded against 10 stated
  with nothing (above).
- Stage 7 inherits, by name: 11_heart's six; `calculix_study` and
  `tube_study`'s goal reductions (unchanged from M1); and whether an input
  nobody gave should be a question rather than a refused study.
- Not done here, said: a refusal about two domains names one, the one whose
  step raised it; going back on the *other* - the resolver's inventory per
  cell beside the file's electrophysiology - would need the refusal to carry
  both. Measured in this corpus: the six on 11_heart.
