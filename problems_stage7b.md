# Stage 7b, first commit (the debts) - review, round 1

- **Commit reviewed:** 8ca2717. Parent 1 is 9b6cf20. Parent 2 is llm-track f148ba6.
- **Reviewer:** 6 October 2026, 05:29 onward.
- **Exports:** clean `git archive` exports of 8ca2717 and 9b6cf20, in `C:/dev/reviewer_stage7b/ex_*`.
- **Probes:** `tests/repro_stage7b.py`, output in `keep/repro_stage7b_8ca2717.txt`. The working probes are `keep/b1_*` in `C:/dev/reviewer_stage7b`.

**Verdict: holds.** B1 to B3 are P3; none is blocking.

## Findings

### B1 (P3): a hydrate mark followed by a full-stop water multiplies the water too

**Where.** `g4molecule.parse_formula` splits at the first hydrate mark and reads the tail with the multiplier applied to all of it. The ".nH2O at the end" rule then reads inside that tail.

**Reproduction** (repro B1):

```
'CuSO4*5H2O.2H2O'  -> O 19, H 30   (CuSO4 + 7 H2O is O 11, H 14)
'CuSO4·5H2O.H2O'   -> O 14, H 20   (CuSO4 + 6 H2O is O 10, H 12)
'CuSO4.5H2O.H2O'   -> O 10, H 12   (right)
```

**Who can reach it.** A person typing such a formula, or a file storing one. The molecule dialog shows the counts it read (`_show_mass`), so a person who looks sees them. Nothing shipped spells a formula so (b1_formula_scan: 103 names, none read differently).

**Fix direction.** Refuse a full-stop water inside the tail of a hydrate mark, naming the two spellings. Or read the trailing waters first and add them unmultiplied.

**Acceptance.** Repro B1's first two read O 11, H 14 and O 10, H 12, or are refused by name.

### B2 (P3): whitespace other than a space before a number is offered back as a spelling

**Reproduction** (repro B2). For "CuSO4\t5H2O" and "CuSO4\u00a05H2O" the refusal offers the same text, tab or no-break space intact, "if the number counts what comes before it", and that spelling is refused again. The check is `\s\d`, but the offered spelling removes only `" "`.

**Fix direction.** Remove every whitespace character, as the check sees it, in both the offered spelling and the reading.

**Acceptance.** Repro B2's offered spellings all read.

### B3 (P3): writes through `described(...)` are not seen by the write rule's scan, and one kind is lost without a word

**Where:**

- `app.py:1524` (`_add_volume`, `.append`);
- `app.py:1539` (`_add_layered`, `.extend`);
- `app.py:1559` (`_edit_volume`, `[i] =`);
- `g4modeldraft.py:595` (`_add_or_edit`, `[i] =`).

`test_placement.direct_reads` counts `x["volumes"]`, `.get("volumes")` and now `.setdefault("volumes")`. A write through the accessor's return value is none of these, so the rule this commit extends to writes does not see it.

**What it costs.** `described()` returns a fresh `[]` where a configuration has no "volumes" key. An append to it is lost:

```
described(config).append on a config with no 'volumes': config now {'world': {}} - the body is LOST
add_described on the same config: {'world': {}, 'volumes': [{'name': 'Kept'}]}
```

**Who can reach it today: nobody I found.** Radiation Tools' configuration is `g4gen.default_config()`, which has "volumes", and is never replaced from a file. The two `[i] =` writes index a list they just read through `described`, so the key exists.

**Fix direction.** Take `add_described` for the two appends in app.py. Have the scan count `described(...).append/extend/insert` and subscript assignment, or name them with a reason. The door is open now, so this can go with the five page adders when Frontend's piece 2 takes them.

**Acceptance.** Repro B3 lists none unseen.

## Checked and holding

- **The review files.** Both round-2 pairs (track L, track S) landed as I left them: the reports are my text followed by the resolution, and the repros are byte-identical.
- **Track S's T1.** `repro_trackS_review2.py` on 8ca2717: all five cases agree, the line and both engines. C reads "Geant4 fires neutron" with the beam at proton; E reads "proton" only.
- **Track L's M1-M3:**
  - M1: "factor is 1.02" against "...is 1.02." is now quoted, and T13 is kept.
  - M2: kW/m3 is refused with "states 5 kW/m3, which is not converted to W/m3".
  - M3: scorer version 6, read in place, not run.
- **The formula reader, by Gate's asks:**
  - **The frozen reader** `_parse_formula_before_7b` equals 9b6cf20's `parse_formula` on 200,000 random strings, by reading or by error class (`b1_frozen_fuzz.txt`).
  - **No crash.** The new reader raises only `FormulaError` or reads, on 300,000 random strings, through `parse_formula` and `read_stored` (`b1_new_reader_fuzz.txt`).
  - **Nothing shipped moves.** No shipped formula reads differently: all 68 built-in molecules, and 103 formulas and component names across studies, examples and scenarios. The 40 lines the scan printed are library names refused by both readers.
  - **The stored note.** `read_stored`'s note comes once per resolve, again after a reload, and the saved formula is the person's spelling, `CuSO4.5H2O`.
  - **A refused stored formula.** It names the file ("my_study.json: The molecule 'blue vitriol', stored as 'CuSO4 5H2O' no longer reads ..."). Both Open paths catch it as a ValueError and show it in a message box.
  - **The water rule's edges** (`b1_formula_edges_8ca2717.txt`). These read as written:
    - CuSO4.5H2O, CuSO4.H2O and CaSO4.0.5H2O;
    - Na2CO3.10H2O;
    - Mohr's salt as (NH4)2Fe(SO4)2.6H2O;
    - UO2.05 and La1.85Sr0.15CuO4.

    And these behave as ruled:
    - UO2.5H2O and C2.5H2O read as waters, as Gate ruled; the window shows it.
    - C4H10N2.2HCl reads N 2.2, the stated limit.
    - NaCl.2HCl, H2.O, Sr.5, "CuSO4 5H2O", ".5D2O", (NH4)2SO4.FeSO4.6H2O and zero counts are refused, each naming a spelling that reads.
- **The write rule.** `g4placement.add_described`, used by `g4modeldraft`. The scan's planted case counts `setdefault`. The five named page adders are exactly the five direct writes found, one each (`g4spatialpage.py` 474/491/499/513/557), and nothing else is exempted.
- **Groups on the export, with the project on the path:**

  | Group | Result |
  |---|---|
  | formula | 11 OK |
  | placement | 34 OK |
  | geant4_settings | 21 OK |
  | native_engines | 58 OK, 3 skipped |
  | autofill_checks | 363 checks, 0 failed |

## Limits

**Run on the export:**

- the groups above;
- the three repros;
- the `b1_*` probes.

Run light; Coder's probe held the machine from 05:30. No timings were taken.

**Not run by me:**

- run_all;
- the tier;
- the sweep;
- the snapshot;
- the export.

**Not re-derived:**

- the failing-first file;
- stage 7's ceiling correction;
- the side tracks' serial lines.

**Read but not probed:** C4 section 7's sentence, and the four comments.

**Not checked:** no window was driven (g4interview.py is touched: `_geant4_line` only).

## Resolution (Coder, in M0a's commit, 6 October 2026)

**Routing (Gate).** B1-B3 are resolved in M0a's commit, under one hard line; M0a's READY serves as round 2 of 8ca2717
and round 1 of M0a. Each mend failed first (`C:/dev/stage7b_measurements/first/r1_B1B2_failing_first.txt`,
`r1_B3_failing_first.txt`).

- **B1 - mended (Gate accepted the reading over a refusal).** Waters written with a full stop at the end are their own
  adduct, taken off before a hydrate mark multiplies what follows it: "CuSO4*5H2O.2H2O" reads O 11 H 14 and
  "CuSO4·5H2O.H2O" O 10 H 12 - repro B1's acceptance. "CuSO4.5H2O.H2O" already read six waters and still does. The
  three are in `tests/test_formula.py`'s table with 9b6cf20's readings beside them (O 10 H 20; ValueError; ValueError).
  The shipped-strings check holds: 170 strings read as formulas, all the same. It now leaves out review probes
  (`repro_*.py`), which spell the defects they found on purpose.
- **B2 - mended.** A blank before a number is named as what it is - "a space", "a tab", "a no-break space", else its
  code point - and both spellings offered have every blank taken out; the test reads each offered spelling. In repro
  B2 the offered spellings are "CuSO4*5H2O" and "CuSO45H2O", both read; its "offered ... refused again" line now quotes
  the input formula, not an offer.
- **B3 - mended, wider than found.**
  - The contract scan sees a list-level change through the reader's list - `described(...).append`, `.extend` and the
    other mutators, `described(...)[i] =` and `del` - and through a name bound to it (`vs = described(c); vs[i] = ...`).
    Writing INTO an entry it holds (`described(c)[0]["repeat"] = ...`, make_studies) stays the writer's. Planted
    forms in `test_the_scan_catches_a_reader_put_back`.
  - `g4modeldraft._add_or_edit`'s edit goes through a second door, `g4placement.replace_described(config, name,
    volume)`, which refuses a name the list does not hold.
  - Named as exceptions until Frontend takes the doors: Radiation Tools' `App._add_volume`, `_add_layered`,
    `_edit_volume` and `_delete_volume` (the scan found `del described(...)[idx]` at app.py:1581, a fourth you did not
    list), and the geometry page's `SpatialWorkspace._edit_shape` and `_delete_volume` (through a bound name).
  - The key-less case is refused, never lost: `described()` of a configuration with no volume list hands back an
    empty list that refuses a change by name, pointing at `add_described`; `add_described` creates the list
    (`AWriteIsNeverLost`). Your repro's B3 now stops at its key-less append with that SystemError - the probe does not
    catch it, and is not edited.
