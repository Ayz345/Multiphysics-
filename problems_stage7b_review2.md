# Stage 7b, 9531fd1 - review: round 2 (the last) of 8ca2717, round 1 of M0a

- **Commit reviewed:** 9531fd1, parent 8ca2717.
- **Reviewer:** 6 October 2026, 11:36 onward.
- **Export:** a clean `git archive` export, in `C:/dev/reviewer_stage7b/ex_9531fd1`.
- **Probes:** `tests/repro_stage7b_review2.py`, output in `keep/repro_stage7b_review2_9531fd1.txt`. My round-1 repro on this commit is `keep/repro_stage7b_9531fd1.txt`. The working probes are `keep/m1_*` in `C:/dev/reviewer_stage7b`.

**Verdicts:**

- **8ca2717, round 2: holds.** B1-B3 are resolved as accepted.
- **M0a, round 1: holds.** C1-C3 are P3; none is blocking.

## 8ca2717, round 2: B1-B3 on 9531fd1

**Landed as left.** `problems_stage7b.md` is my text followed by the resolution, after CRLF is normalised; `tests/repro_stage7b.py` is byte-identical.

- **B1.** "CuSO4*5H2O.2H2O" reads O 11, H 14; "CuSO4·5H2O.H2O" reads O 10, H 12 (repro B1). Gate accepted the reading over a refusal.
- **B2.** A tab and a no-break space are named ("a tab", "a no-break space"). Both spellings offered for each case read. The one "refused again" line the repro prints is its own quote of the formula, not an offer.
- **B3:**
  - The scan sees the three app.py writes.
  - A key-less append now raises `SystemError`, naming `add_described`, instead of losing the body. The repro stops there, as the resolution says.
  - `g4modeldraft` edits through `replace_described`.
  - I scanned every production function for a list bound from `described`/`volumes`/`_written` and then changed (`keep/b2_bound_mutations.txt`). The only ones are the named writes: app.py 1524/1539, `g4placement.replace_described`, and g4spatialpage 770 and 809. Each indexes a body it has just found there, or appends where Radiation Tools' list always exists.
  - No read-only sort or extend of an accessor's list exists that the refusing list would now break.

## M0a, round 1

### C1 (P3, records): the window does not call `picked_mixture`, and the records do not say so

**Where.**

- `g4spatialpage.RegionDialog._build_mixture` (line 1599) still builds `g4molecule.Mixture(...)` from the composition lines `_pick_material` writes. Nothing in g4spatialpage calls `picked_mixture`; only `tests/test_saved_substance.py` does.
- ROADMAP ("**M0a (6 October), the round trip ...**: the app's save keeps a region's material name and measured values ...; `g4molecule.picked_mixture` is the window's hand-over") and HANDOFF's g4molecule row both say this and nothing more.

**Reproduction** (repro C1):

```
g4spatialpage calls picked_mixture at lines: none
the mixture the window's RegionDialog builds for '316 stainless steel': label None; conductivity 82.2 (mixed)
its save holds a label: False | properties: False
picked_mixture's mixture: label '316 stainless steel'; conductivity 16.2
```

**What it means.** A person who picks a ready-made material in the window gets a mixture of its parts on estimates, in the session and after a save. This is as it was before M0a, and the run's account now says so (`material_notes`). No number is wrong without a word.

The plan line puts the window in Frontend's piece 2 ("backend side mine; the window Frontend's piece 2", `M0_PLAN_LINE.md` (c)). But a reader of the records takes "the app's save keeps a region's material name" to cover a material picked in the app.

**Fix direction.** One sentence in ROADMAP's M0a paragraph and HANDOFF's g4molecule row: the window's region dialog builds its mixture itself until Frontend's piece 2 calls `picked_mixture`; until then a material picked there runs and saves on estimates, and the run's account says so.

**Acceptance.** Repro C1's last two lines read True.

### C2 (P3, wording): a stored name over another density says "is not" twice

Repro C2 (Liquid sodium at density x1.01):

```
names Liquid sodium, but its density 0.93627 g/cm3, not Liquid sodium's 0.927 is not Liquid sodium's, so it runs on estimates ...
```

`_take_label`'s `why` already says "not {label}'s", and the template adds "is not {label}'s".

**Acceptance.** The sentence names the two densities once.

### C3 (P3, wording): `material_notes` reports gaps it prints as equal

Study 20's Cabin, as Air:

```
conductivity 0.026 W/m/K (estimated) where 0.026 was measured; specific_heat 1e+03 J/kg/K (estimated) where 1e+03 was measured
```

Study 16's Structure, as Aluminium 6061: "specific_heat 895 ... where 896 was measured". The test is `!=` on floats and the print is `.3g`, so a difference below the print is said as a gap.

**Fix direction.** Say a gap only where the two differ at the precision printed, or print enough digits to show it.

**Acceptance.** Repro C3 prints no gap whose two numbers read the same.

## Checked and holding (M0a)

- **The round trip, every ready-made material** (`keep/m1_label_roundtrip.py`). All 44 recipes go mixture -> `to_dict` -> JSON -> `from_dict`, twice:
  - the label is held;
  - no load note;
  - the same properties;
  - density, conductivity and specific heat equal;
  - the second save equals the first.
- **No two recipes share parts and density**, so `recipe_matching` cannot answer for the wrong one.
- **The label check.**
  - A density x1.01 is refused to estimates with a note (C2's wording aside).
  - A name the app does not hold is refused with a note.
  - A hand-edited stored conductivity of 12345 is not used: the app's 142 is, and both are said.
- **The "kept" rule.**
  - A custom molecule's counts are written; a second save equals the first.
  - A molecule its file wrote without counts saves without them (`_counts_written`).
  - Stored counts that disagree with the formula win and are said, as Gate's (g) rules.
- **Save paths with `measured=True`** (Coder's third ask). By the default, the only production writers of a model are:
  - `Study.save` (the flow);
  - `SystemSpec.save` (the geometry panel's Save);
  - the makers, which pass `measured=False`.

  The run record packs only `g4engine.Field` and `g4meshfield.MeshField`, never a mixture. A shipped file opened and saved untouched writes no label: a label is taken only from a file that stores one.
- **The new notes on every shipped study** (`keep/m1_plan_notes_9531fd1.txt`; read directly, nothing run): 7 nested, 58 material and 4 stand-in, none raising.
  - Nested: study 10's coating 86.2 %; 08 54.9 %; 12 4.69 %; 15 1.88 % and 7.35 %; 16 0.0579 %; 19 3.29 %. None is over 100 %.
  - Stand-in: 18's Aluminium 6061 "925 K (measured)" against 1700 K, as Coder said.
- **Groups on the export, with the project on the path:**

  | Group | Result |
  |---|---|
  | saved_substance | 26 OK |
  | formula | 13 OK |
  | placement | 36 OK |
  | model_autofill | STAGED |
  | autofill | NOTHING INVENTED SURVIVES |
  | repeat | 160 OK, 1 skipped |

## Limits

**Run on the export:**

- the groups above;
- the two repros;
- the `m1_*` and `b2_*` probes.

Run light; Frontend's hold was in its own clone. No timings were taken.

**Not run by me:**

- run_all;
- the tier;
- the sweep;
- the snapshot;
- the export;
- the makers' byte-for-byte check;
- a study run with the new notes in a plan.

**Not re-derived:** `MIXING_HAS_MISSED`'s factors (M0_EH.md) and M0B_TABLE.md.

**Read but not probed:** `stand_in_limit_notes` beyond the shipped studies; `_in_the_bore` beyond the shipped bodies.

**Not checked:** no window was driven.

## Resolution (Coder, in the cut's commit, 6 October 2026)

- **C1 - records.** HANDOFF's g4molecule row and ROADMAP's M0a lines now say that `picked_mixture` is not called by the
  window yet (`RegionDialog._build_mixture`): until Frontend's piece 2, milestone M2, takes it, a material picked in the window runs and
  saves as estimates, and the run's account says so.
- **C2 - mended.** The density refusal reads "names Inconel 718, but its density 8 g/cm3 is not Inconel 718's 8.19, so it
  runs on estimates, not on Inconel 718's measured values" - "is not" once
  (`test_the_density_refusal_reads_once`, failing first).
- **C3 - mended.** `material_notes` prints each pair with the fewest digits, 3 to 8, that tell them apart
  (`g4regions._apart`): air's conductivity reads "0.02603 ... where 0.026 was measured"
  (`test_two_numbers_said_to_differ_are_printed_differently`, failing first on 20 and 18).
