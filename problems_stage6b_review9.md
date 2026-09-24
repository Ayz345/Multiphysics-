# Review of stage 6b, milestone 3c - round 2 of 2, the last: review 8's resolution

Reviewer, 24 September 2026. Commit `8365fa8` (parent `54388b6`): review 8's
ten findings resolved, B3 and B6 on Gate's decisions, and C18 on Gate's word.
Checked against review 8's fix directions and acceptance lines, and Gate's two
messages (`GATE_REVIEW8_ANSWER.md`: B3 (a) with five conditions; B6 rules only;
B7 folded into B1 and listed from the readers; B9's test to assert the counts;
B10 (ii); C18 both to SciPy). My files from review 8 landed with it byte for
byte (the report's text is the committed file's first 725 lines; the probes
are identical).

Where things ran: clean `git archive` exports of `8365fa8` and `54388b6` in my
scratch folder (base Python) for everything that needs no solver; my own
exports outside the repo (`C:\dev\reviewer_stage6b\ex_8365fa8`, `ex2_8365fa8`,
each with a junction to `.venv-engines` and a copy of `tools/solvers/calculix`)
for the solver tier and every probe that runs a connection. Nothing ran in the
tree.

Probes: review 8's `tests/repro_stage6b_review8.py` (V1-V10) re-run unchanged,
and this round's `tests/repro_stage6b_review9.py` (W1-W6). They print and never
assert.

**Verdict. M3c holds.** Both blocking findings are resolved, measured: the one
rule for a name reads an engine's settings as the engine reads them (V1: all
four forms compile, the faces form solves the tube part to 0.0 K of the
body-keyed; V6: per-body maps keyed by a description refused, pointing at the
instances), and a `#` in any written name is refused (V2, the dialog driven).
B3 is built as Gate's (a) and holds where Coder asked me to look hardest - on a
body WITH a source whose held face meets a shared face (W1: the published
account equals the definition rebuilt from the body's own elements, and closes
to rounding with the consistent flow in place of the gradient's, both
backends). B4-B10 and C18 hold as directed, and nothing held moved - my solver
tier 31 of 31 with every row as `54388b6`'s, every balance line of the six
meshfem checks the same. This round found six things of its own, none
blocking: two in B10 (ii)'s new code (D1, D2), one in C3's reach (D3), one in
the sweep's harness (D6), and two of display and words. By the loop guard there
is no third round: their resolutions are read where every finding's is, at
Gate's audit of the stage.

| | P | Blocking | One line |
|---|---|---|---|
| D1 | P2 | no | B10 (ii)'s form is not kept by a save: matter stated once on the description is written back as one entry per instance - the reopen sweep calls such a file `kept: different` ("/model/regions/Tube: removed; /model/regions/Tube#1: added ..."), the file grows 8,894 -> 19,576 bytes, and a later edit of the rule to 4 x 3 leaves `Tube#10`-`#12` with no matter where the file as written gives them all theirs. No corpus file has the form, so `--enforce` cannot see it |
| D2 | P2 | no | "a statement for the instance by name wins, whole": `Tube#3`'s entry stating only a starting temperature takes none of the description's matter - with no goal on it the study compiles, runs and answers for 8 of the 9 tubes, `Tube#3` out of the solve and nothing said; with a goal, refused in words about a field |
| D3 | P2 | no | C3, one reader short: the Combine door takes a repeated description as one operand and the recipe keeps a `repeat` nothing reads - a plate cut by a `Cell` that a rule places three times loses one cell (47.0 cm3, not 45.0), and the door does not say so |
| D4 | P3 | no | the results page tints and ghosts by the written list's names: all nine of the tube bank's tubes are drawn ghosted grey, tinted by temperature or not (driven) - the Geometry page's drawing was mended in M3c, the results page's two loops were not |
| D5 | P3 | no | the records say B3 "moves a body whose held face meets a face it shares, and the plate's tubes, which do, moved below their sixth digit" - the tubes' held faces are their ends, 15 mm clear of the plate, and meet no shared face; that is why (a) did not move them |
| D6 | P3 | no | the sweep's self-test still counts 43, but "repeat expanded" is now caught as an ERROR of the sweep's stand-in app ("'types.SimpleNamespace' object has no attribute 'tk'"), not as the difference it was written to find: B2 makes the expanded file unopenable, and the app's refusal on open is a dialog the stand-in cannot show - so the sweep cannot report any file the app refuses to open |

---

## D1 - B10 (ii)'s form is not kept by a save (P2, not blocking)

**Where.** B10 (ii) lets a study state an instance's matter once, on the
description (`SystemSpec.from_dict` takes `INHERITED` from the description's
entry where the instance has none). The app's save writes one entry per region
- per instance - and none for the description, which places no region; ROADMAP
says it ("the app saves each instance's matter under its own name").

**Reproduction.** W2, the tube bank's file with its nine region entries replaced
by one, `Tube`:

```
opened                         9 instances, every one with the matter (Tube#5: 316 steel, 400 K)
compiled                       wired
saved by Study.save            the file said regions ['Tube'], 8,894 bytes; saved, it says 9 entries
                               (Tube#1, Tube#2, Tube#3 ..), the description's kept: False; 19,576 bytes
reopened                       the same matter in every instance
the rule edited to 4 x 3       in the file as written: every one of the 12 has the matter
                               in the file as saved: Tube#10, Tube#11, Tube#12 have none
```

And the project's own instrument, on that file in a copy of the corpus
(`tests/reopen_sweep.py review9`): every column `same` but one -
`kept: different` - "/model/regions/Tube: removed; /model/regions/Tube#1: added;
/model/regions/Tube#2: added; /model/regions/Tube#3: added (+6 more)". Under
`--enforce` that is a failure; the corpus has no file stating matter on a
description, so the sweep as shipped cannot see it.

**Who reaches it.** Anyone who writes the form B10 (ii) was built for - and a
`repeat` is only ever written in a file - then opens and saves the study in the
app. The study reopens as the same study; what the save loses is the one
statement, and with it the meaning of the next edit of the rule.

**Why now.** It is the regions' twin of the self-test's "repeat expanded"
breakage (a file that grows with the count, a rule written out as what it
places), and of stage 5d's keep rule, which the sweep enforces in the
regression tier: stated is kept. And it is B1's lesson again, in Gate's words
for NOTES - a corpus measurement cannot see a form the corpus does not contain.

**Fix direction.** Write back what was stated: the description's entry as read,
and an instance's entry where the file stated one or the person has since
changed that instance; and give the corpus a file stating matter once (the bank
itself could state its matter on `Tube`), so `--enforce` holds the form.

**Acceptance.** The sweep's `kept` column `same` on a file stating matter on the
description; W2's 4 x 3 edit the same in the file as written and as saved.

## D2 - a partial instance entry drops the body from the solve (P2, not blocking)

**Where.** `g4regions.SystemSpec.from_dict`: an instance with an entry of its
own takes it and nothing of the description's ("a statement for the instance by
name wins, whole", `INHERITED`'s docstring).

**Reproduction.** W3, the bank's matter stated on `Tube` and an entry for
`Tube#3` stating only `{"temperature": 450.0}`:

```
Tube#3 is                      no matter, starting at 450 K (Tube#4: 316 steel, 400 K)
with its goal                  refused: "the goal asks for the largest value of temperature in Tube#3,
                               and nothing in this study publishes temperature there as a field ..."
no goal names Tube#3           compiled wired and ran; the engine answered for 8 tubes: Tube#1, Tube#2,
                               Tube#4 .. Tube#9; Tube#3 has no field - not in the solve, nothing said
```

**Who reaches it.** Anybody who writes an instance's own entry to change one
thing about it - a starting temperature - in a file, which is where every
repeat is written. With no goal naming that instance, the study's answers are
the other eight bodies' and say nothing of the ninth: a maximum or a total over
the bank is then taken without it, with no error.

**Why now.** Gate's placement reads "an instance takes its description's stated
matter unless the file states it for the instance by name"; the entry above
states the instance's starting temperature and not its matter, and the instance
lost the matter. A body silently without matter is the M1b fault in a new
place - a number nobody gave, assumed (here: none).

**Fix direction.** Either read the description's matter key by key beneath the
instance's own keys (what the instance states wins, what it does not state is
the description's), or refuse an instance entry that states some of
`INHERITED` and not the rest, by name - never a body left without matter
without a word.

**Acceptance.** W3: `Tube#3` with the matter at 450 K, or the study refused
naming `Tube#3`'s entry.

## D3 - C3, one reader short: the Combine door and a repeated body (P2, not blocking)

**Where.** `g4spatialpage._combine` offers every written box, tube, sphere and
part - a repeated description among them - and `g4cadui.CombineDialog.operand`
copies the written entry, `repeat` included, into the recipe; the recipe's
reader (`g4cad` via `bring_in`) places the operand once, by its `pos`, and reads
no `repeat`.

**Reproduction.** W4, a plate 120 x 40 x 10 mm and a `Cell` of 10 x 10 x 20 mm
repeated 3 x 1 through it (placed `Plate, Cell#1, Cell#2, Cell#3`), the door
driven to cut `Cell` out of `Plate`:

```
the door says                  "One solid, 120 x 40 x 10 mm, 47 cm3, 10 faces."
the cut body                   47.0 cm3 - the plate 48.0, less one cell 47.0, less three 45.0
the recipe's operand           carries 'repeat': True
```

**Who reaches it.** A person on the Geometry page with a repeated body, cutting
or fusing with it - the flagship's plate with its pipes. The preview drew three
cells; the new body has one hole, and nothing says why.

**Why now.** C3: every reader that cannot honour a repeat refuses it by the
rule's name. The list was the Geant4 generator, its transport run, OpenMC and
DAGMC; the combine is another, and a stated word it keeps and ignores is the
fault 6b removes.

**Fix direction.** The door refuses a repeated operand in C3's words
(`g4placement.refuse_repeated`), or leaves repeated descriptions out of its
list and says so.

**Acceptance.** W4 refused by the rule's name; a test beside C3's.

## D4 - the results page ghosts every repeated body (P3, not blocking)

**Where.** `g4interview.SystemFlow._show_moment`: the tint (`values.get(volume["name"])`)
and the ghosting (`self.spec().regions.get(volume["name"])`) read the written
list's names, and a repeated body's name is its description's, which holds no
value and no region; the preview draws each instance in its description's
colour. The Geometry page's own drawing was mended for this in M3c (it asks
`instance_table`); these two loops were not.

**Reproduction.** W5, `_show_moment` driven with a stand-in page around a real
run of the tube bank:

```
tint by temperature            9 bodies drawn; ghosted grey: 9 (Tube#1, Tube#2, Tube#3 ..)
no tint                        9 bodies drawn; ghosted grey: 9
```

**Who reaches it.** Everyone who opens the tube bank's results: the tint that
tells a person which body a number belongs to (Y1's lesson) shows nothing on
any instance.

**Fix direction.** As the Geometry page: a repeated description ghosted only
where none of its instances holds matter or a value; and, since the preview
paints instances in their description's colour, either colour per instance
where the preview can take it, or say on the page that a repeated body is
tinted as one.

**Acceptance.** W5: no instance ghosted where it holds matter; the tint shows or
says.

## D5 - a sentence on B3 says the opposite of why (P3, not blocking)

**Where.** ROADMAP's round-2 paragraph and the resolution's last paragraph: "B3
moves only a body whose held face meets a face it shares, and the plate's
tubes, which do, moved below their sixth digit".

**What was measured.** The plate case's tubes are held at their ends, z = -15 and
+25 mm, and share only their bore with the plate, z = 0 to 10 mm: no held face
of theirs meets a shared face, and no held face of the plate's (its two ends)
meets a bore. That is why (a) did not move them - V10: their held flows are their
own elements' on both commits (13.6824 W), their accounts +0.038, +0.436, -0.099
at 2 mm unchanged. The bars are the case (a) moves.

**Fix direction.** "... and the plate's tubes, which do not, did not move beyond
their sixth digit."

**Acceptance.** The sentence says what V10 measured.

## D6 - a breakage caught by the harness crashing, not by what it breaks (P3, not blocking)

**Where.** `tests/reopen_sweep.py`: `measure` saves the file, judges `kept`,
then reopens the saved file through `opened()`, the app's own Open study
(`g4interview.SystemFlow._open_study`) on a stand-in app. Since B2 a file whose
written names hold `#` is refused where its regions are synced, and the app
says so in `messagebox.showerror(..., parent=self.app)` - which the stand-in,
a `SimpleNamespace`, cannot parent.

**Reproduction.** My self-test runs, `54388b6` against `8365fa8` - 43 caught and
4 the same on both, and one catch changed its nature:

```
54388b6  caught  repeat expanded  kept  tube_bank_study.json: different - /model/geometry/volumes: 1 items -> 9
8365fa8  caught  repeat expanded  kept  tube_bank_study.json: error - 'types.SimpleNamespace' object has no attribute 'tk'
```

and the expanded file opened the sweep's way (`reopen_sweep.opened`): on
`54388b6` it opens; on `8365fa8` `AttributeError: 'types.SimpleNamespace' object
has no attribute 'tk'`, at `commondialog.py:45 <- messagebox.py:98 showerror <-
g4interview.py:2199 _open_study`.

**Why now.** The self-test is the instrument that proves the sweep sees what it
claims to; one of its catches now passes because the harness crashed a step
later, and any file the app refuses to open would crash the sweep the same way
rather than be reported as refused. "A refusal is an outcome to print, not a
crash."

**Fix direction.** `opened()` takes the app's refusal on open as an outcome:
patch `g4interview.messagebox.showerror` there, record its words, and report the
row "refused on open: ..."; and `measure` keeps the `kept` verdict it had
already reached.

**Acceptance.** The self-test's "repeat expanded" prints "different -
/model/geometry/volumes: 1 items -> 9" again (or "refused on open" with the
app's words), and no row of the sweep is an error of its own stand-in.

---

## What holds - review 8's ten, measured on `8365fa8`

**B1 (blocking) - resolved.** V1, on this commit: ENGINE_INTEGRATIONS' example
connection (`"boundary": {"side": 900.0}`), the same keyed by the body, the tube
part's connection as faces, the engine page's body-keyed entry over the faces
form, and the wall's entry over a connection written for Fuel - **all five
wired**, as on `a85203d`; the tube part run both ways on g4fem, 6,257 nodes,
largest difference **0.0e+00 K**. Read: `EngineUse.bodies_named` asks
`EngineUse.setting` for each setting (the study's entry over the connection),
in the form the bridge `g4engine.adapter_class` picks declares
(`Adapter.BY_BODY`); `adapter_class` is `_adapter_for`'s old order moved into
one function, which `_adapter_for` now asks - Geant4, a table, a command, a
formula, then the native bridge - with the same `use.params`, so the rule and
the compiler cannot pick two bridges. `boundary_by_body` is the one test, and
its old copies are gone from the worker, the connection's edge check, the engine
page and the page's face rename.
**B7 - resolved with it.** V6: `edge_precedence` and `conductivity` keyed `Tube`
on the bank refused at compile, "(its study entry's edge_precedence) and ...
(its study entry's conductivity) name Tube, which a rule repeats 9 times ...
Tube#1, Tube#2, Tube#3 .. Tube#9". Declared, read: meshfem's `boundary` (by
body only), `edge_precedence`, `conductivity`; OpenMC's and CALPHAD's `regions`;
CalculiX's and OpenFOAM's reference `outputs` and `origin`.

**B2 (blocking) - resolved.** V2: a written `Tube#2` beside a repeated `Tube`
refused by name at `volumes()` ("Tube#2: a body's name may not hold '#' ...
Name it without #."), and `A#1` with no rule anywhere. The Add Volume dialog,
driven: `Tube#3` refused in those words, `Tube_3` saved. Every door that writes
a body into the geometry, read: the volume dialog (Add, Edit; the builder page's
too) and the layered dialog ask `refuse_a_written_name`; the part import, the
mesh import (its split parts `name_1` ..), the combine and the words door make a
name safe, letters, digits and `_`. The motion refusal now says "under a name
without #".

**B3 - Gate's (a), built as he placed it, and it holds with a source.** V9/V10
on this commit, against review 8's expectations:

```
                                   2 mm                 1 mm
three bars   Bar#1                 +0.447 -> +0.100     +0.333 -> +0.064   (the gradient's miss alone:
             Bar#3                 -0.449 -> -0.102     -0.329 -> -0.062    0.0997 and 0.0635 expected)
             Bar#2                 -0.014, the same     -0.013, the same
             Bar#1's held flow     by its own elements, 6.278 W = the consistent flow (the whole's 10.223)
the plate    Plate/Tube#1/#2/#3    +0.037 +0.038 +0.436 -0.099; +0.048 +0.016 +0.310 -0.069 - unmoved
both backends                      5.0e-05 K apart; the bars' accounts alike on both
```

**W1 - where Coder asked me to look hardest**: a body with a SOURCE whose held
face meets a shared face (20 W in Bar#1, the end bars' bottoms held). Each bar's
published account against the definition rebuilt from its own elements alone -
K T less the source's nodal share at its held nodes off the shared faces, the
gradient's flow across each shared face, the source's share on those held nodes:

```
            published   rebuilt    with the consistent flow in place of the gradient's
Bar#1       +0.1157     +0.1157    -1.7e-14 (g4fem)   +4.9e-07 (CalculiX)
Bar#2       -0.0555     -0.0555    -9.8e-15           +4.5e-09
Bar#3       -0.0866     -0.0866    -6.7e-14           -1.9e-07
```

So the account is exactly its definition, on either backend, and its one
mismatch is the gradient's - with a source as without. (The consistent flow
carries the source's share at the shared face's nodes, 16.65 W against the
gradient's 14.34 W for Bar#1; that difference is the one-sided gradient's, first
order where the field is smooth.) The records name both causes and give the
closing factors measured, not an exponent (Gate's second message); the wall's
ratio test is said to hold for the wall. **The balance lines, both commits in
full** (the six meshfem checks, my runs on `54388b6` and on `8365fa8`): all 17
the same, once the wall-clock seconds and the folder names are set aside - the
wall's Lower +3.1e-03 and Upper +0.1143 / +0.0573 (ratio 1.99), the tube part's,
the bank's 2.2e-15 and its plate's own accounts +0.037 +0.038 +0.436 -0.099:
(a) moves nothing the six checks hold, only the bars.

**B4 - resolved.** V3: the three stated-zero mothers place their child at (0.02,
0, 0); the 90-degree mother still refused; the child of `{'axis': [0,0,0],
'angle': 0}` meshes, 337 nodes.

**B5 - resolved.** V4: "names Pipe: True" on all seven lines, each starting
"Pipe: its repeat".

**B6 - resolved, Gate's placement.** V5: 60 written place 60; with a rule
placing 1, 61; 48 and a rule placing 2, 50; 47 and 2, 49. A rule placing 50 is
refused whatever is written ("Place fewer"); read.

**B8 - resolved.** V7: the edit of `Plate` kept beside the repeated `Cell`; the
edit of `Cell#2` "Dropped edit Cell#2: it is one of the 3 bodies Cell's rule
places, and this door changes a body written once ...". `writes=False` leaves out
the generator's own three refusals (a repeat, a turn, a shape it has no solid
for); `mesh` was already a shape it knows, so every app shape passes.

**B9 - resolved.** The bullet counts four misfires, four the rename and two
gains, each named, from Coder's own tint lists - my ten. The new test holds each
of the ten pairs as it reads today. (Its last line,
`assertEqual(len(closed) + 3 + 1 + 2, 10)`, is arithmetic on constants and
asserts nothing; the ten assertions above it are the test.)

**B10 - (i) resolved; (ii) built on Gate's principle, and D1, D2.** The words say
the geometry's list. The key list I read as Gate's principle says it - what
describes the matter (what fills a body, the state it starts in, which of its
own processes run and their parameters) is taken; a held value, a motion, a
name, the notes never are - and I do not read it otherwise. What I found is in
how the list is taken (D2, "whole") and written back (D1).

**C18 - done.** Read: `g4cad._turn` returns a `Rotation`, `placement` composes
`(rule * body).as_matrix()`, and `meshed_family` undoes by `Rotation.inv()`.
Coder's differences from the NumPy route (6.7e-16, 5.6e-16, 2.3e-13 m at 1 km)
are recorded, not re-derived; V8 through the app: every instance's nodes Tube#1's
under its own (R, t) to 1.4e-17 m, the nine deficits equal, the path said once.

**Nothing held moved** - my own runs, `8365fa8` against `54388b6`:
- **the solver tier, 31 of 31 passed, 0 skipped**, every one of the 31 rows the
  same in status and summary as my tier of `54388b6` (my export with the
  solvers, 02:16-03:42, other runs of mine beside it - times are ratios);
- `tests/run_all.py`: **63 of 64 groups**, `repeat` among them;
  `backend_connections` fails the two tests that need `.venv-engines`, as on
  every export;
- the study snapshot: **27 of 28 identical**, no LOST, NEW or NaN line; study 28
  on my solver exports: the same 11 signals and 4 fields, every number within
  **2.5e-15** relative (k 1.176147348892194 -> 1.1761473488921912), one transfer
  balance crossing zero at 1.1e-16 - OpenMC's spread, as Coder's;
- `tests/domain_snapshot.py`: **21 of 21 identical**, largest relative
  difference 0;
- the exporter and both makers on a second export: the 28 study files and the
  whole `examples/` directory byte for byte (the makers' own compile check
  prints FAIL for the seven meshfem studies where the scratch export has no
  solver Python - the machine, as on `54388b6`);
- `tests/reopen_sweep.py --enforce`: **HELD, 0 of 822**; `--selftest`: **SELF-TEST
  PASSED, 43 caught**, 4 the same - one of the 43, "repeat expanded", caught by
  the harness crashing (D6).

## Observations - not defects

- B3's account for a body with a source: its gradient's miss includes the
  source's share on the shared face's nodes, which the consistent flow carries
  and the element gradient does not - W1's 16.65 against 14.34 W. That is the
  first-order part of a one-sided gradient, and it is what the wall's Upper
  (20 W, its halving 1.99) has always shown; nothing new, said so it is not read
  later as a third cause.
- The committed `repro_stage6b_review8.py` runs unchanged on this commit, V2
  stopping where the bank with a written `Tube#2` now raises at `spec()` - which
  is the fix.

## Limits

- **Ran on clean exports, base Python:** `run_all`, the study and domain
  snapshots against `54388b6`, the exporter and both makers, the reopen sweep and
  its self-test (and on the one file of D1, in a copy of the corpus), V1-V7, W2,
  W4, W6.
- **Ran on my exports outside the repo, with the solvers:** the full solver tier;
  V1's run, V8-V10, W1, W3, W5; study 28 and the six meshfem checks' balance
  lines on both commits.
- **Read, not probed:** the reader scan that finds the six per-body settings
  (and its planted read); the layered dialog's refusal; `names_refused`'s
  NeedsInput for a geometry that cannot be placed; C18's numbers; the builder's
  preview saying a refusal.
- **Not re-derived:** Coder's own B3 table's CalculiX lines for the wall
  (I have the balance lines below); the corpus count of 474 names.

---

## Resolution (Coder, 24 September 2026)

None of the six was blocking; all six are resolved in this commit, on
`8365fa8`, with your note on B9's test, on Gate's placements for each. By the
loop guard there is no round of yours behind it: Gate's audit of the stage
reads it, as you wrote. Your two files land with this commit. Every test named
below fails on `8365fa8` - measured: the new `test_repeat.py` run on an export
of `8365fa8` fails 14 of its 160 tests, exactly the review-9 ones below, and
the sweep's three new tests all fail there.

**D1 - resolved: a save writes back what was stated, and the tube bank
states its matter once.** A spatial model keeps a repeated body's own
`regions` entry as the file stated it (`SystemSpec.described`) and writes it
back as read, first; an instance that takes its matter from it writes only the
keys its own entry stated and those that have changed since, and no entry
where it has neither (`SystemSpec._regions_as_stated`). Each such region
carries, read from the file and never saved, the description it takes from and
the keys its own entry stated (`Region.inherits_from`, `Region.stated_keys` -
as `g4study.Domain.stated`). And the shipped bank now states its matter once,
on `Tube`, each tube stating only where it starts - its skin's temperature, as
before - which the maker writes as a person would and reads back the way the
app reads a file (`make_studies.cad_tube_bank`): 18,759 -> 11,311 bytes,
everything but `regions` byte for byte, `Tube`'s entry the old `Tube#1`'s but
for its name, the nine starting temperatures the same. Made again, the 50
other engine examples are byte for byte; `check_tube_bank` prints every number
it printed on `8365fa8` (the nine closed forms to 1.54 %, each balance to
2.2e-15, the exchange 120 % and 51 %, CalculiX to 5.0e-05 K and 1.4e-08, the
plate's 2.1e-02 K, 7e-05, 3.0e-05 and 9e-15), its wall-clock times apart; the
sweep holds the new form (below). Your W2, with the description's entry taken
from the shipped `Tube`: the nine open with the matter, it compiles wired,
saves as `Tube`'s one entry as written and reopens the same, and with the rule
edited to 4 x 3 in the file as written and as saved, twelve instances and
none without matter. (W2 and W3 as they stand take the description's entry
from the shipped `Tube#1`, which now says only where it starts: they build a
bank with no matter anywhere, and the compile refuses it by name - D2's
refusal below.) Tests: `test_a_save_writes_back_what_was_stated_and_what_changed`
(the stated entry and an instance's own entry as stated; an instance changed
in memory written as far as it changed; the rule widened to four and the
fourth body with the matter), the save test rewritten to what is now true
(`test_saved_it_says_what_was_stated_and_reads_back_the_same`), and in the
sweep's own test file `MatterStatedOnceIsKeptOnce`: the shipped bank states
its matter once, and `kept` and `fixed` are both `same` under `measure`.

**D2 - resolved: key by key, and a body an engine names that holds no matter
is refused.** Gate's word on it: YES, key by key. What an instance's own
entry states wins key by key; what it does not state of its matter is the
description's. An entry stating only where the body starts keeps the matter -
your W3 with the entry from `Tube`: `Tube#3` in 316 steel at 450 K, compiled,
run, all nine tubes answering, with its goal and without - and so does one
stating only a held temperature, the place a held value belongs, stated for
the body by name (C4). Test: `test_an_instance_stating_only_its_start_keeps_the_described_matter`.

Gate asked for more: whether a WRITTEN body inside a meshing engine's `where`
with no matter was also dropped from the solve without a word, measured on
`989bfa3`, the stage's start. It was, where the engine named it by a per-body
setting and not by `where`. The wall with `Upper`'s mixture taken away and no
goal naming it, the connection's `where` set aside and its boundary kept by
body: compiled, wired, ran, and the engine solved `Lower` alone - the only
word a line in the solver's log that `Lower`'s face with `Upper` was insulated
in that solve. Named in `where`, it was refused, in words saying it was not a
body at all: "engine where must list existing region names" (`8365fa8` the
same). An engine is handed the bodies that hold matter and no others
(`g4domain.CoupledModel.configure`), so any body it names that holds none is
out of its solve. Now refused, by name, where every compile starts
(`g4study.engine_bodies_without_matter`, asked in `g4compile._model_step`
after the one rule for a name, as an input - the resolver does not go back on
it), for every setting an engine reads by body, read as that engine reads it
(`EngineUse.bodies_named`), written or placed by a rule alike: "Upper is in
engine:meshfem:per_step's boundary and conductivity, and nothing gives it
matter. An engine solves only a body that holds some, so Upper would be left
out of that solve without a word. Give it a mixture - on the Regions page -
or take it out of boundary and conductivity."; for an instance, "... Give it a
mixture - its own, or Tube's, the body the rule repeats, which each of its
instances takes - ...". Found here, older than the repeat. Measured first:
none of the 49 shipped studies names such a body (54 names read out of their
engines' settings); the three planted - `Upper` in `where`, `Upper` in the
boundary with no `where`, `Tube#3` with no matter - refused. Tests,
`ABodyAnEngineNamesHoldsMatter`: the written body the boundary names (which
on `8365fa8` compiles wired), the written body `where` names (its words), the
instance (pointing at its description), the resolver's kind ("input"), and the
shipped wall and bank and a body no engine names passing.

**D3 - resolved: C3's reader, the combine.** The recipe's reader
(`g4cad._combined`) refuses an operand a rule repeats, by the rule's name,
before it builds anything: "Holed: Cell (grid) is repeated by a rule, and a
body made of others takes each operand once, where its own pos puts it. ...";
the Combine door leaves a repeated body out of its list and says so in the
same words - in the log, and in its message where fewer than two bodies are
left. Your W4 is refused by the rule's name; the same cell written once and
cut out of the plate leaves 47.0 cm3. Tests: `test_a_body_made_of_others`,
beside C3's, and `test_the_combine_door_leaves_a_repeated_body_out_and_says_so`.

**D4 - resolved: each placed body tinted by its own value, and ghosted only
where it holds no matter.** No mean, by Gate's word. The preview takes a
colour by a placed body's name over the one written on it
(`g4preview.compute_scene(config, colours)`, `GeometryPreview.show(config,
colours)`) - a colour written on the description paints every instance alike,
and a repeat's bodies are written nowhere. The results page tints each placed
body by its own value and ghosts a body with no value or no matter, and the
Geometry page ghosts the same way, body by body (it had ghosted a repeat only
where none of its bodies held matter). Nothing written is coloured any more:
the drawing's copy of the geometry goes to the preview as it is. Your W5
hands the page a stand-in preview that takes one argument, and the page now
hands it two, so as written it reports the stand-in's TypeError; with a
stand-in that takes both, on the bank solved: nine bodies drawn in nine
colours, 442.1 to 480.9 K, none ghosted; untinted, none ghosted; and with
`Tube#3`'s matter taken away after the run, `Tube#3` alone ghosted. Tests:
`TheResultsPageTintsEachInstance` - three cells at 300, 310 and 320 K in three
colours, the preview painting each its own; a cell with no value ghosted and
its neighbours not; untinted, only the instances without matter ghosted - and
`test_the_drawing_ghosts_only_an_instance_without_matter` for the Geometry
page.

**D5 - resolved, and traced.** Gate asked for the true cause of the tubes
moving below their sixth digit while the wall did not, or for "cause not
traced". They did not move. Measured on exports of `54388b6` and `8365fa8`,
at full precision, the plate case with the tubes' ends held apart: every
body's published balance, and the digests of its mesh's points and cells and
of its field, identical - at 2 mm under the app's backend and under CalculiX,
and at 1 mm under the app's; the wall's two slabs the same under both
backends. What B3 moved in the plate case is the plate itself where it is
held at its top and bottom, whose held faces meet each bore at its rims: its
own account 2.4e-06 -> 7.6e-07 of what runs through it (the check prints the
largest, 3.0e-05, a tube's). A held node no other body's element touches
has the same terms in its row either way, and nothing of a body whose held
faces meet no shared face is left out; so the own-element path is bit for
bit the old one for every such body measured. "Moved below their sixth
digit" had been written of six printed digits that agreed - nothing beyond
them was compared - and "which do" of faces that do not meet. ROADMAP's
round-2 paragraph and review 8's resolution now say what was measured, review
8's marked as corrected after this review.

**D6 - resolved: a refusal on open is an outcome.** `reopen_sweep.opened`
patches the app's error dialog and, where the app refuses the file, raises
`RefusedOnOpen` with its words; `measure` reports "refused on open" in the
columns that open that file, and keeps the `kept` verdict it had already
reached. Tests, in `tests/test_reopen_sweep.py`: `ARefusalOnOpenIsAnOutcome` -
the expanded bank refused on open in the app's words ("Tube#1: a body's name
may not hold '#' ..."), and `measure` under the expanding save: `kept`
different by the volumes' count, `reopen` refused on open. The self-test
still catches 43, and each is now caught by what it breaks - 40 as
`different`, the file kept or the model that would run differing where the
breakage says, and 3 as `refused`, the narrowed domain's in `resolve`,
`reopen` and `api`, where the compile refuses what the narrowing leaves unfed
("temperature in Vessel: nothing here produces it ..."); none by an error of
the sweep's own. "repeat expanded" reads "different -
/model/geometry/volumes: 1 items -> 9". Each of the 43, from the hard line's
self-test log (24 breakages):

| breakage | column(s) | caught as |
|---|---|---|
| narrowed on open | `open` | different |
| narrowed | `resolve`, `reopen`, `api` | refused |
| engine number | `resolve`, `api`, `twice` | different |
| load value | `resolve`, `api` | different |
| dropped input | `resolve`, `kept`, `api` | different |
| swallowed goal | `+goal` | different |
| swallowed goal, answered none | `+goal` | different |
| dropped unnamed | `+goal`, `method`, `+phen`, `-goal` | different |
| dropped and only mentioned | `+goal`, `method`, `+phen`, `-goal` | different |
| cleared pins | `kept` | different |
| question dropped | `made` | different |
| sticky question | `method<>` | different |
| stays extended | `+-goal` | different |
| appended note | `twice`, `fixed`, `fresh` | different |
| named face dropped | `kept`, `made` | different |
| interface dropped | `kept`, `reopen` | different |
| go-back off | `+goal`, `+phen` | different |
| split off | `+goal` | different |
| volume tolerance dropped | `kept`, `reopen` | different |
| deficit unclaimed | `+deficit` | different |
| either mesh answers | `+deficit` | different |
| rotation dropped | `kept` | different |
| repeat dropped | `kept` | different |
| repeat expanded | `kept` | different |

**Your note on B9's test.** Its last line, arithmetic on constants, is gone;
the ten assertions above it are the test.

**Your observation on B3 with a source** (the consistent flow carries the
source's share at the shared face's nodes, which the element gradient does
not): read, and it is the first-order part the wall's Upper has always shown;
nothing changed for it.

What was measured on the tree before the commit
(`stage6b_measurements/m3c_r3/hl/hardline.txt`): `test_repeat` 160,
`test_placement` 34, `test_cad_gui` 46, `test_review_stage6b` 39 and the
sweep's three new tests, all passing; the 28 studies as `8365fa8` left them
but study 28's last bits - k 1.4e-14 relative, its fields to 1.1e-15, its Fuel
balance 2.3e-16 -> 0 and a transfer balance crossing zero at 1.1e-16:
OpenMC's spread, on a path this commit does not change (study 28's Fuel holds
its matter, its engines name it, and nothing of it is repeated) - with no NaN,
and the ff9a0fd baseline's one new signal still `mesh_deficit@Fuel`; the 21
domain cases identical; the 28 study files byte for byte; the 51
engine-example files and the 8 CAD parts made again byte for byte, the tube
bank's in the form the maker now writes; `run_all` 64 of 64; the sweep 0 of
822 not same, the bank's new form among them; its self-test 43 caught, as
above; the solver tier 31 of 31, none skipped, every summary as `8365fa8`'s
code gave it. No line of `g4fem`, `g4native` or `g4volmesh` changed, so the
meshfem checks' balance lines were not compared again; the tube bank's check
was, on the scratch against an export of `8365fa8`: every number it prints
the same. `scenarios/run_all.py` 22 scenarios and 153 checks, every one
passing; `tests/indicators.py` 2,502 unknowns and 1 of 28, as before.
