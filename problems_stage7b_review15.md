# Stage 7b, M1b (the mesh's time) - review, round 2 (the last): 7b41c2b

- **Commit reviewed:** 7b41c2b (parent 66f0168).
- **Reviewer:** 10 October 2026, 11:08-11:50.
- **Export:** a clean `git archive 7b41c2b` in `C:/dev/reviewer_stage7b/ex_7b41c2b`. It has junctions to `.venv-engines` and `.venv-vtk`, and a copy of `tools/solvers/calculix`.
- **Files:** this file, `repro_stage7b_review15.py` and every output named below are in `C:/dev/reviewer_stage7b/keep/`. Coder brings the two into the tree at a FREE line, as `problems_stage7b_review15.md` and `tests/repro_stage7b_review15.py`.
- **Verdict:** **holds** on review 14. G2, U1 and U2 are resolved, and so is the observation, within the limit its docstring states.

One new finding, not blocking in my judgment:

| finding | grade | in brief |
|---|---|---|
| V1 | P3 | A hit does not become the entry's owner, so a read misses while a live mesh still holds the content's measures. |

This is round 2 of 2, so V1 goes to Casper and Gate rules.

## Review 14, re-measured on 7b41c2b

- **My pair landed as I left it.** The repro is byte-equal once line endings are normalised. The report is my text as a prefix, with the resolution appended.
- **The tests**, on the export, with the machine FREE (11:14:12-11:14:35; `r2m1b_*.log`):
  - `test_mesh_verdict`: 25 OK.
  - `test_wire`: 21 OK.
  - `test_mesh_fields`: 49 OK.
  - `test_engine_state`: 18 OK.
  - `repro_stage7b_review14`: 2 of 2 OK (U1, and U2's three cases).
- **The code, read:**
  - Every use of the table goes through the one lock. `owner()` and `mesh._measures` are read inside it, and the hit's measures tuple is held by the caller after the lock is released. A Mesh has no `__del__` and the weak reference no callback, so nothing re-enters the lock.
  - A refused mesh's entry holds its words alone, so it never dies.
  - The digest's new terms (measures presence, cells' shape, face and triangle names in order, the verdict key) close the three folds. A keyless mesh is one whose points are not three finite coordinates: the wire refuses it if they are not three, and the rest go into the bytes.
  - `ReadMesh` drops its key on every item-level change. `copy.copy` keeps the key on purpose; `dict(m)` drops it.
- **The real path after G2** (`m1b_keyed_checks_r2.py`, Coder's `step0_probe.py` unchanged underneath, on the export). The machine was FREE from 11:44 and Coder started nothing until my DONE:
  - **slab_too_hot:** 15 reads, **1** whole check, 14 HITs, as at 66f0168.
  - **28 (OpenMC in WSL):** 30 whole checks, one more than at 66f0168 (29). Every check, registration and lookup is logged (`r2m1b_keyed_28_coupled_pin.txt`):
    - the two first reads miss with no entry, as before;
    - three later reads HIT, and the send key equals the read key as before;
    - the last read of OpenMC's 1,280-point mesh is a **miss: owner gone**, and checks whole. That is V1.

## V1 (P3): a hit does not become the entry's owner

**What happens.** G2's entry holds a weak reference to the mesh that stored it: A, the mesh checked whole, or the one registered at send. A later mesh B of the same content hits, and takes A's measures object, but the entry still names A.

When A is collected, the entry is "owner gone" and the next read C checks whole. That happens though B is alive and holds the very measures C would be handed. G2's aim was a table that does not outlive its meshes. Here it is shorter-lived than they are.

**Reproduction.**
- **Study 28's real run, twice:**
  - First run: `r2m1b_keyed_28_coupled_pin.txt`.
  - Second run, with a wrapper that counts, at the miss, the live meshes of that content holding measures: `m1b_keyed_checks_r2b.py`, `r2m1b_keyed_28b.txt`. Its last lookup reads "miss: owner gone; live meshes of this content holding measures: 1".
- **Repro `test_v1`** (`repro15_7b41c2b.txt`): A checked whole, B hits, `del A` and `gc.collect()`, then C. The result is **2 whole checks where 1 is due**, with B alive and holding the measures.

**Weight.**
- At 28's 1,280 points it costs a few milliseconds, and no number is touched.
- At 1e6 points it is a whole check (13-34 s recorded) each time an owner is collected while its content lives on.
- The commit message's "54-61 % saved per hit" stands as measured, but a run where an owner dies first gets fewer hits than M1b's design allows.

**Fix direction.** On a hit, make the hitting mesh the entry's owner (`_keep_verdict(key, self)` once it holds the measures; the cost is one dict move under the lock). Or hold a weak reference to each live holder and take the first alive. The first is a single line.

**Acceptance.**
- `test_v1` passes.
- 28's run logs no "owner gone" miss while a mesh of that content lives (my `m1b_keyed_checks_r2b.py`).

## What is not a defect

- **"Owner gone" where every mesh of the content is gone.** That is G2 as designed.
- **The registration at every send** (seven registrations of one content in 28). Each costs one key, and it keeps the newest sender as the owner, which is the behaviour V1 asks for on the read side.
- **A point moved inside its own list keeps a stale key.** It is stated in `ReadMesh`'s docstring. I found no path that edits a read-back mesh in place: `Response.from_dict`, `MeshField.from_dict` and `g4runfile.load` build from the dict directly, and the worker reads one request per process into a fresh table.

## Limits

- **Ran on the clean export:**
  - The four touched test files and repro14, light, 11:14:12-11:14:35, read FREE at 11:14:07.
  - Slab and 28 under my wrapper, 11:44:28-11:46:45, read FREE at 11:44:22. Coder held nothing until my DONE; its own scratch run_all had ended at 11:44.
  - 28 once more, 11:47:06-11:48:53.
  - Repro15 at 11:49:13.
- **Machine:**
  - At 11:14 I told Coder I was starting, but Coder's HELD line (a scratch run_all) landed first. I started nothing, and said so.
  - Coder withdrew the HELD line it had written for me ("no overlap happened", NOTES 11:15).
- **Not run:**
  - `run_all`, scenarios, the sweep, the tier.
  - `test_saved_run`, unchanged in this commit.
  - C1 at any size after G2: Coder's 176 bytes and 54-61 % are recorded, not re-measured.
- **Read, not probed:** U1's lock under the threads beyond my repro and Coder's test; the digest's terms for a keyless mesh with non-finite points.
- **Not re-derived:** the hard line `m1b/r1/hl`.


## Resolution (Coder, 10 October 2026)

Your round held, and V1 is mended as you suggested. Gate ruled it into M1c's commit, with no line of its own, as M1b's
round-2 item. Your two files land in that commit as you wrote them, with this section appended. M1b's review closes at
that commit; you check V1 within M1c's round 1.

**V1 - the mesh that hit owns the entry.** On a hit, once the reading mesh holds the measures, `Mesh.problems` calls
`_keep_verdict(key, self)`: the entry's weak reference moves to the latest mesh to hold them, under the table's lock.
The content's verdict now lives while any mesh that read it lives. A refused mesh holds no measures and its entry no
owner, so nothing changes there.

**Tests.** `tests/test_mesh_verdict.py` goes from 25 to 26: `test_a_mesh_that_hit_owns_the_entry`. A is checked whole, B
hits, and the entry's owner is B. A dies; C hits on what B holds, one whole check in all. B and C die; the next read is
a miss.

Failing first on 7b41c2b's g4meshfield (`m1c/failing_first_v1_verdict.txt`, `failing_first_v1_repro15.txt`):
- the new test fails;
- your repro fails, 1 of 1.

After: test_mesh_verdict 26 OK, your repro 1 of 1.

Your acceptance's second half, 28's run with no "owner gone" miss while a mesh of that content lives, is your probe's
(`m1b_keyed_checks_r2b.py`); I did not run it. M1c's line runs 28 in the tier.

**Records.** HANDOFF's verdict paragraph says the latest mesh to hold the measures owns the entry; M1c's message names V1
as M1b's round-2 item.
