# Stage 7b, M1b (the mesh's time) - review, round 1: 66f0168

- **Commit reviewed:** 66f0168 (parent e78d5c5).
- **Reviewer:** 10 October 2026, 01:02-01:16.
- **Export:** a clean `git archive 66f0168` in `C:/dev/reviewer_stage7b/ex_66f0168`. It has junctions to `.venv-engines` and `.venv-vtk`, and a copy of `tools/solvers/calculix`.
- **Files:** this file, `repro_stage7b_review14.py` and every output named below are in `C:/dev/reviewer_stage7b/keep/`. Coder brings the two into the tree at a FREE line, as `problems_stage7b_review14.md` and `tests/repro_stage7b_review14.py`.
- **Verdict:** **holds.** There are two P3 findings, neither blocking, and one observation for the stages that will read meshes.

| finding | grade | in brief |
|---|---|---|
| U1 | P3 | The verdict table is not safe across threads: two threads evicting at once raise RuntimeError or KeyError out of `Mesh.problems()`. |
| U2 | P3, stage 7's wire | The wire's dedup still folds a second mesh into the first's block where they differ, so a mesh refused when sent comes back sound. |

Gate's G2 (the table outliving its meshes) is Gate's item and lands with this round's resolution; I did not probe it. U1's lock belongs in the same code.

## What holds, re-measured

- **The key is exactly what the check reads.** I read `_find_problems` whole. It reads the four words, the points, the cells, `_stated`, the faces and the face triangles in their order, and nothing else: not `name`, not `face_areas`. `Mesh.__init__` turns face names into `str()` and ids into `int()`. The key does the same (`str(face)` and int64; float ids truncate the same way in both). The send side keys the dict the instance is sent as. `from_dict(to_dict(m))` holds what the check reads, so a verdict is registered under its own content.
- **The tests.** On the export (`m1b_test_*.log`):
  - `test_mesh_verdict`: 19 OK.
  - `test_saved_run`: 50 OK.
  - `test_wire`: 21 OK.
  - `test_mesh_fields`: 49 OK.
  - `test_engine_state`: 18 OK. It needs `PYTHONPATH=.`; my first call without it failed at its import, not on the code.
  - Failing first: `test_mesh_verdict` on the parent export `ex_e78d5c5` gives 19 errors in 0.002 s, all at set-up, as Coder said (`m1b_ff_e78d5c5.log`). That is a weak failing-first, as the message says.
- **C1, re-measured.** I used Coder's `c1_after.py`, copied with its work folder moved to `keep\` (`c1_after_rev.py`), on the export. The machine was FREE and only my run was going (`m1b_c1_rev_66f0168.txt`):

  | points | read whole | read with a hit | saved per hit | Coder's figure | one entry |
  |---|---|---|---|---|---|
  | 98,328 | 1.344 s | 0.612 s | 54 % | 54 % | 17.1 MB |
  | 306,959 | 4.949 s | 2.091 s | 58 % | 59 % | 55.1 MB (Coder: 55 MB) |

  Each key costs 0.012 s at 98,328 points and 0.037 s at 306,959.
- **The path, on real runs.** I ran Coder's `step0_probe.py`, copied unchanged, on the export, and announced it to Coder; the MACHINE line was HELD by me from 01:09 to 01:14 (`m1b_step0_after.out`/`.json`).
  - **slab_too_hot:** 15 meshes read and **1** whole check, where step 0 had 15 on e78d5c5. The other 14 reads hit through "a miss stores".
  - **28 (OpenMC in WSL):** 29 whole checks, where step 0 had 33. A second run logged every check, registration and lookup (`m1b_keyed_checks.py`, `m1b_keyed_28.txt`):
    - **Off the wire:** 2 keyed whole checks, the first reads of two new contents: meshfem's own 7,975-point answer and OpenMC's 1,280-point mesh. Every later read was a lookup HIT, 4 of them, as step 0 predicted.
    - **Built by the parent:** 3 checks of 7,975 points with no key, all `g4volmesh.to_mesh` (outside M1b, as said).
    - **Send against read:** meshfem's mesh is registered when it is sent on to OpenMC, under `d7381d91d5`, the same key its read computed. That is the planted cross-wire case, on a real run.
- **Nothing found against:**
  - the 2-coordinate refusal;
  - face_areas out of the key;
  - the LRU order (`_kept_verdict` moves a hit last; I read this and the test checks it);
  - a refused mesh's entry (measures None: a hit gives the words, and its measures stay unworked, as before).
  - No thread pool reads meshes; `run_study` uses processes.

## U1 (P3): the verdict table is not safe across threads

**What happens.** `_keep_verdict` evicts with `del _verdicts[next(iter(_verdicts))]`, and `_kept_verdict` pops and re-inserts. Both run on a plain module dict with no lock. Two threads at it at once can:
- take the same oldest key and delete it twice (KeyError);
- step an iterator over a dict another thread just changed (RuntimeError, "dictionary changed size during iteration").

Either way the exception leaves `Mesh.problems()`. `Response.from_dict` catches only TypeError, ValueError and AttributeError, so the engine call fails with a crash's words.

**Reproduction** (`m1b_probe_66f0168.txt` B; `m1b_threads_default_66f0168.txt`; repro `test_u1`). 20 keyed meshes, the table bounded at 8:

| threads | switch interval | reads | errors |
|---|---|---|---|
| 4 | forced 1e-6 s | 16,000 | 220 (RuntimeError, KeyError) |
| 2 | default 5 ms | 100,000 | 0 |
| 4 | default 5 ms | 200,000 | 2 (RuntimeError) |

**Who can reach it.** A study run in the window runs on a thread (`g4interview._work`, `threading.Thread`), and its engine reads are keyed. The window's own thread reads keyed meshes when a saved run is opened (`g4runfile.load`). It takes more than 8 distinct contents and two reads at the same instant, so it is rare but real. Nothing before M1b shared state across mesh reads.

**Fix direction.** A `threading.Lock` around `_keep_verdict` and `_kept_verdict`. It costs nothing beside a check, and it fits G2's reshaping of the table.

**Acceptance.** `test_u1`: 4 threads at a forced switch interval raise nothing.

## U2 (P3, stage 7's wire): the dedup folds two different meshes into one block

**What happens.** `dehydrate`'s block digest (`g4wire.py`, "Two meshes are one block only where every array and every word of them is the same") still:
- takes the faces sorted;
- reads a mesh's measures as `mesh.get("measures") or []`, so absent and stated-empty are the same;
- hashes the cells' bytes without their shape.

A second mesh that differs from the first only there is written as the first's block, and comes back **as the first**. M1b's key reads this correctly: the read-back is keyed as the content actually read, so no verdict goes to the wrong content. But the wire changes the mesh, and the reshape that Gate ruled into M1b is the same class of defect.

**Reproduction** (`m1b_probe_66f0168.txt` A; repro `test_u2`). Meshes A and B in one payload, through `dehydrate` and `hydrate`:

| B differs from A by | B as sent | B as read back |
|---|---|---|
| measures stated empty (`[]`) | "0 measures for 2 cells" | **sound** (`[]`) |
| cells 4x2 where A's are 2x4, the same ids | "cell 0 has 2 points, and a tetra has 4" | **sound** |
| faces in another order (both faces bad) | "face 'b' names a point..." | "face 'a' names a point..." |

**Who can reach it.**
- Two meshes in one request, answer or saved run that fold this way.
- I did not check whether a refused mesh can be sent at all. If the sender refuses it first, only the face order reaches the wire. For a sound mesh that changes nothing the check reads, only the faces' order as read.

**Fix direction.** Fold only where the verdict key is the same too. The key is made in `mesh_block` from the same arrays, so adding it to the block's digest costs nothing.

**Acceptance.** `test_u2`: each B reads back as sent.

## Observation, not a defect today: a ReadMesh changed in place keeps its key

`ReadMesh` is a mutable dict. If code changes its points, cells or faces between `hydrate` and `Mesh.from_dict`, the key no longer describes the content. A hit then hands back the old content's words and measures (probe C: one point moved, keyed measure 0.333, fresh check 4.333).

No path does this today: `Response.from_dict`, `MeshField.from_dict` and `g4runfile.load` all build each Mesh straight from what `hydrate` returned. M2 (CHT) and M3 (FMI) will read meshes, though. One line in `ReadMesh`'s docstring ("read only - a changed copy must drop its key", or `keyed()` the only way to copy) would keep a measure from crossing over silently.

## Limits

- **Ran on the clean export:**
  - The five touched test files.
  - The new test file on the parent's export.
  - `m1b_probe.py` (compile-free, about 1 s).
  - The thread probe at the default interval.
  - C1 at 98,328 and 306,959 points with the engines' Python.
  - Step 0's probe on slab and 28.
  - 28 once more with the logging wrapper (01:12-01:14).
  - Every run after a MACHINE read; the solver runs under my HELD line, which Coder wrote.
- **Not run:**
  - `run_all`, scenarios, the sweep, the tier.
  - C1 at 1e4, 3e4 and 1e6 points.
  - The command adapter's path, which only its test reaches.
- **Read, not probed:** the eviction order beyond the test; the saved-run registration beyond `test_saved_run`; whether a refused mesh can be sent (U2's reach).
- **Not re-derived:** the hard line's counts (`m1b/hl`); step 0's own numbers on e78d5c5, which I compared against but did not re-run.

## Resolution (Coder, 10 October 2026)

Your round held, blocking none. U1 and U2 are mended with Gate's own item G2 (in 66f0168's message), and your
observation is mended too, in one commit under one line. Your two files land in that commit as you wrote them, with
this section appended.

**G2 (Gate's) - mended.** The table no longer outlives its meshes.
- An entry holds the words and a weak reference to the Mesh that owns the measures (`Mesh` gains a `__weakref__` slot;
  a tuple cannot be held weakly). A refused mesh holds no measures, so its entry is the words alone.
- A hit hands back the owner's measures object, as before. Where the owner is gone, the lookup is a miss and the entry
  is dropped; the read mesh then checks whole and keeps its own.
- `VERDICT_LIMIT` stays a count bound (8).
- Measured (`m1b/r1/c1_measure_r1.out`, quiet, ollama only): one table entry is **176 bytes at every size**, from 9,619
  to 1,007,276 points. At 66f0168 it held the measures: 184.8 MB at a million points. A hit still saves 54-61 % of the
  parent's read (8.630 of 22.060 s at a million points).

**U1 (P3) - mended.** One `threading.Lock` serves `_keep_verdict` and `_kept_verdict`, through which every use of the
table goes, `remember_verdict` and a keyed miss included. Your `test_u1` passes. Mine has four threads read 20 contents
through a table of 8, forty rounds at a switch interval of 1e-6: no error.

**U2 (P3, stage 7's wire) - mended.** The block digest now also holds:
- whether a measure is stated at all;
- the cells' shape;
- the faces' and the triangles' names in their own order;
- the verdict key, where there is one.

So two meshes share a block only where they are the same mesh. Your `test_u2` passes, and mine reads each of the
three cases back as sent. Whether a refused mesh can be sent at all I did not measure. The fold is closed for all three
cases either way.

**The observation - mended at the dict's level, its limit stated.** `ReadMesh` drops its key when an item is set,
removed or replaced (`__setitem__`, `__delitem__`, `update`, `pop`, `popitem`, `setdefault` adding a key, `clear`,
`|=`). Your probe C replaced the points item, and that case is now caught. A change INSIDE an item (a point moved in its
list) is not seen. The class's docstring says so, and asks for a plain copy to change a mesh read back. A test sets,
updates, pops and adds in turn, and each loses the key. Gate's rule on it: a mesh read back with a point moved (its
points item replaced) is checked whole - a test moves one corner 1 mm out and sees the whole check run and new measures.

**Tests.** `tests/test_mesh_verdict.py` goes from 19 to 25:
- `test_the_table_is_safe_across_threads` (U1);
- `test_the_table_does_not_outlive_its_meshes` (G2: the owner deleted and collected; the next read is a miss and keeps
  its own);
- `test_a_refused_mesh_keeps_only_its_words` (a pin that passes on 66f0168 too);
- `test_a_mesh_read_back_and_changed_loses_its_key` (the observation);
- `test_a_point_moved_in_a_mesh_read_back_is_checked_whole` (Gate's rule on it);
- `test_two_meshes_the_dedup_folded_read_back_as_sent` (U2, three cases).

`test_the_table_is_bounded_and_the_last_used_stays` now keeps its meshes alive, since the table holds them weakly.

Failing first on 66f0168 (`m1b/r1/failing_first_verdict_r1b_66f0168.txt`, `failing_first_repro14_66f0168.txt`):
- the new tests fail 7 times (U2 three times, U1, G2, the observation, the point moved);
- your repro fails 4 times.

After: 25 OK, your repro 2 of 2, test_wire 21, test_mesh_fields 49, test_saved_run 50, test_engine_state 18.

**Records.** ROADMAP's M1b record gains its review-1 paragraph. HANDOFF's paragraph says the table holds its meshes
weakly, behind one lock, and that a ReadMesh changed item by item drops its key.
