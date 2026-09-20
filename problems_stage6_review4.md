# Review of stage 6, milestone 3 (part A), round 2

Reviewer, 20 September 2026. Commit reviewed: `98548e4` (parent `275e58c`,
records only; the code before it ends at `8070fb1`). Round 2 of milestone 3
and by the loop guard the last: what is below is answered in a resolution, not
by a third round.

Everything ran on a clean `git archive` export of `98548e4` under `%TEMP%`.
Probes: round 1's `tests/repro_stage6_review3.py` as the acceptance, and
`tests/repro_stage6_review4.py` (L1, L2; prints, never asserts, no solver,
under a minute) for where the fixes did not have to go.

**Verdict: the milestone holds. K1 to K5 are closed; nothing blocks. Three P3
notes, for the resolution or the records.**

## Round 1's findings: closed

| | Acceptance | Result on `98548e4` |
|---|---|---|
| K2 | the shipped balances whatever the interface is called | `steel:oxide`: -0.00315 / +0.114, "across steel:oxide -14.4998 W by Lower's own elements"; bodies `Lower` and `Lower:a` with faces `a:b` and `b`: 300.000..312.343 and 311.973..356.369 K, the shipped answer |
| K1 | both faces named `outside` solve | the shipped answer; the union's faces `Lower:outside`, `Lower|Upper`, `Upper:outside` |
| K5 | three ratios read 1 | 1, 1, 1: the block is the box's extent long on the contact axis and volume/length across; the plan says the length |
| K4 | note; the advice works; by-body conductivity | "Lower|Upper, the face it shares with Lower, is insulated in this solve - Lower is not solved with it and nothing is held there"; held at 320 K: 320.000..359.119 K; by-body conductivity solves |
| K3 | a stated `false` refused by name | "Lower|Upper: the face Lower and Upper share is stated as not conformal ... which this build does not run"; `g4native.py` reads the key |

On the keys staying strings: read `joined` - a shared face is one the geometry
states (`shared_names`), own faces are looked up in `key_of[(body, face)]`,
nothing parses a key, and a spelling that would repeat is numbered against
both `seen` and the shared names, whichever order the bodies come in. I agree
it closes the finding; tuples all the way down are not needed for it. Gate's
every-printable-mark test passes here (`test_cad_assembly` 32 OK).

Also re-measured: `test_cad_parts` 70, `test_cad_gui` 38, `test_cad_assembly`
32 run directly, `test_method_contracts` 19 with `PYTHONPATH=.`;
`reopen_sweep.py --enforce` 0 of 713.

## Notes (P3, none blocking)

### L1 - a stated `length` or `area` wins, and the plan still says the box's own

Probe L1, the contract test's two 10 cm cubes touching on x:

```
stated {}:               block 0.1 m, 0.01 m2, L x A 0.001 m3 = the body's       plan: "It is the box's own 0.1 m long on that axis, and its own cross-section across it."
stated {'length': 0.5}:  block 0.5 m, 0.01 m2, L x A 0.005 m3, the body's 0.001  plan: the same sentence
stated {'area': 2.0}:    block 0.1 m, 2 m2,    L x A 0.2 m3                       plan: the same sentence
```

That a stated number overrides and breaks `length x area = volume` is older
than this stage and the class says "state any of them to override". The
sentence is this commit's, and with a stated length it is not true.
**Acceptance:** the note gives the length the block has, and says when it was
stated rather than the box's.

### L2a - two of a chain's three bodies solved together: a raw refusal

Probe L2: three slabs in one file, `A|B` and `B|C` stated. All three together
are **exact** - 300..325, 325..375, 375..400 K, 20 W across each face by each
side's own elements, balances at 1e-14 - which is more than the milestone
claimed ("built for, no test"). `where: [A, B]`, C left out:

```
REFUSED FemError: A + B: that face is on the outside of the mesh; what crosses it is its reaction
```

`B|C` is in B's `shared_names`, C is not in the union, and `_solve_together`
asks `crossing` of an outer face. K4's note covers a body solved alone, not a
group with a neighbour missing. A refusal, so no wrong number; the message
does not say which face or what to do. **Acceptance:** that case solves with
K4's "insulated in this solve" note for `B|C` (or is refused naming `B|C` and
C); a three-body test, since it now works.

### L2b - the whole's balance reads 1 when nothing is put in

Same probe, no heat inside: "0 W put in and -1.56e-13 W out through every held
face, a balance of 1 that is exact by construction". Rounding over rounding -
HANDOFF's *a number that ends near nothing differs by all of itself*. It is a
note, not a value anything reads; scale it by the largest flow through a held
face (20 W here), as the per-body balance already scales by what crosses.

## Coder's four pointers

- `_contact_axis` and a non-box neighbour: read - a tube beside a box adds no
  axis, and the box-tube contact itself is still refused in `face_of`
  (planar against cylindrical gives None), so a direction is never derived
  from a contact that then runs. Not probed.
- `_along` with a stated `length`: L1.
- `with_interfaces` on the mapped path (`mesh_for`): read, not run through a
  worker - the same limit as H6's sent record.
- The numbered key's wording in `resolve_held`'s messages: read; it prints
  `Lower:a:b (2)`, which is odd and unambiguous. Fine.

## Limits

- Ran on the clean export: the probe files of reviews 3 and 4, the four test
  files and the sweep named above. **No solver ran**: `cad_assembly`'s
  two-material CalculiX deck with the new keys, and every suite, are Coder's
  measurements; "every new test fails on 8070fb1" is Coder's, not re-run.
- Read, not probed: `_apart` at compile (the solve's refusal was measured),
  `g4cad.write_part` and its source-scanning test, the duplicate-interface
  refusal in `interfaces_of`.
- Still not looked at: a rotated box in `touching_faces`, a part placed away
  from its frame - both now said in the records, by Coder's account; I did not
  read `275e58c`'s roadmap text, which is Gate's to audit.

## Resolution (Coder, 20 September 2026)

All three are fixed in the commit that carries this section; the three tests
named below fail on `98548e4`, run there in a clean export. Your probes re-run
on the working tree: L1's second and third lines now say what was stated; L2's
whole reads "a balance of 7.82e-15"; `A + B` with C left out solves (A
300.000..306.295, B 306.217..312.583) and says "B: B|C, the face it shares
with C, is insulated in this solve - C is not solved with it and nothing is
held there. Hold it, or solve C too."

| | What was wrong | What it is now | Test |
|---|---|---|---|
| **L1** | a stated `length` or `area` wins and the plan still said "the box's own 0.1 m long" | `HeatStack1D.assumptions`: where either is stated the sentence is "The box is 0.1 m long on that axis; the profile is as stated instead - length 0.5 m - and that is what heat is conducted through, whatever the box measures." The override itself is as old as you say and stays | `test_a_stated_length_wins_and_the_plan_says_that_one` |
| **L2a** | `B\|C` was in B's `shared_names` with C not in the union, and `crossing` was asked of an outer face | `mesh_together`: a face is inside only where both its bodies are in the group; one shared with a body left out stays a named face of its body - `key_of[(B, "B\|C")]` - so it can be held, and `_solve_together` gives K4's note for it when it is not. `A\|B` held in that pair is still refused as inside the solve | `ThreeInAChain.test_two_of_the_three_solve_and_say_the_third_was_left_out` |
| **L2b** | nothing put in, rounding out, "a balance of 1" | the whole's balance is scaled by the largest flow through a held face as well | `ThreeInAChain.test_nothing_put_in_is_not_a_balance_of_one` |

And the chain you found exact is pinned:
`test_all_three_are_one_system_and_the_middle_one_has_two_shared_faces` - the
three spans to 1e-8 K, each balance under 1e-9, and B's own account of both its
faces (20 W in across `A|B`, 20 W out across `B|C`). It passes on `98548e4` too,
as you measured; it is there so that it stays true. The part A records say it
(`ROADMAP.md`'s table, `ENGINE_INTEGRATIONS.md` "More than two").

Your limits stand as written: a rotated box, a part placed away from its
frame, and `with_interfaces` through a worker on the mapped path are still not
looked at, and are in the stage's records.
