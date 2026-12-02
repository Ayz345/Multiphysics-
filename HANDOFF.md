# Handoff

Orientation for whoever works on this app. `README.md` documents it for whoever
uses it.

Read in this order: **Start here**, below, which is current; then
[`ROADMAP.md`](ROADMAP.md), which is the only plan; then the parts of the rest
of this file that your change touches. Read the invariants before changing
anything in the core. [Engine integrations](ENGINE_INTEGRATIONS.md) covers the
six solver bridges, and [Scientific validation](SCIENTIFIC_VALIDATION.md) the
accuracy controls and what the checks here do not establish. Reviews of
finished stages are in `problems.md` (stage 2), `problems_stage3.md` and
`problems_stage4.md`, each finding with its resolution.

---

## Start here

*Current as of 18 September 2026. Beside the stages, the app now draws every
rank a run records and writes it out - see "Visual output" below and
[`VISUALS.md`](VISUALS.md).*

*As of 19 September 2026: stages 0 to 5 of `ROADMAP.md` and stage 5b, which
retired the side channel, are done, and every review of them - stage 2
(`problems.md`), stage 3 (`problems_stage3.md`), stage 4 (`problems_stage4.md`)
and stage 5, twice (`problems_stage5.md`, `problems_stage5_review2.md`) - is
resolved. Every suite passes.*

*Also 19 September 2026: **stage 5c is done** - study 28 couples OpenMC to a
finite-element solve both ways, runs from the app, is refined in space by the
shipped-study sweep, and moved both indicators (below). Every review of it is
resolved: `problems_stage5c.md` (milestones 1a and 1c), `_review2.md` (1b,
three rounds), `_review3.md` (2) and `_review4.md` (3).*

*20 September 2026: **stage 5d is done** - a saved study reopens as the
study that was saved. Resolving a study that is already resolved changes
nothing, for all 28 studies and 16 engine examples, by the app's door and by
`Study.load`'s, and a sweep in the regression tier enforces it. Its three
reviews are resolved: `problems_stage5d.md` (the sweep as an instrument),
`problems_stage5d_review2.md` (the resolver) and `_review3.md` (the end);
`_review4.md` closes them, and its one finding, J1, was fixed on Casper's word
and closed by `_review5.md`. The indicators did not move and
were not meant to. Next is stage 6.*

*Also 20 September 2026: **stage 6, part A is done** - the stage's done-when as
written. A STEP or BREP part is imported, its faces named in the app, a
condition put on a face and the study run under both backends with no solver
case written anywhere; two bodies from one file run as one system with the
face they share named once and used by both. Stage 6 was gated in parts
(`ROADMAP.md` says how), and its four reviews - `problems_stage6.md`,
`_review2.md`, `_review3.md`, `_review4.md` - are resolved. The indicators did
not move.*

*21 September 2026: **stage 6 is done, as part A** - at the checkpoint Casper
moved its milestones 4 to 6 out "for now". They are **stage 6b, parked** in
`ROADMAP.md`, not dropped: the recommender that goes back (15 cases still
asserted refused in `tests/reopen_sweep.py`), one geometry with two
descriptions (DAGMC measured against CSG), and repeated geometry with a part's
placement. Each has a latest point there. Next is stage 7, on Casper's go.*

*24 September 2026: **stage 6b is done** - unparked on Casper's go of 21
September and built as its own stage: the recommender goes back on what the
compiler refuses, a seeded zero means what the catalogue says, one body's two
descriptions are measured against each other (DAGMC measured, not adopted),
a body is solved where it is placed, and a body described once is placed by a
rule and solved as its instances. Nine reviews, `problems_stage6b.md` to
`_review9.md`, every finding resolved; the last code commit is `0470da0`.
The indicators did not move. Next is stage 7, on Casper's go.*

*4 October 2026: **stage 7 is done** - begun 24 September on Casper's go,
closed by him on Gate's audit, which holds on a clean export of `82476e5`
(`C:\dev\stage7_measurements\GATE_AUDIT_7.md`). A study can ask where a
field's largest value is, how much of a body is over a limit and how long a
face stood beyond its criterion, each answered by one copy of the arithmetic
on the mesh's own places; a goal on a field that nothing answers as a field
becomes the user's question; `converge` refines a mesh by the mesh made; a
mesh crosses to a worker and back in a file of its own; and the size at which
each of wire, mapping, backend and store stops being practical is measured.
Six reviews, `problems_stage7.md` to `_review6.md`, every finding resolved;
the last code commit is `37fa4ba`. The indicators did not move. At the close
Casper placed a run saved to disk in stage 7b, comparing two runs at a place
with 7b's saved runs on one mesh and in stage 9 on two, and a place on a goal
for a limit the user states in 7b's plan. Next: the side sessions' branches
merged one at a time, and stage 7b's plan, which Casper set going at the
close.*

*Also 4 October 2026: **side track S is merged - the app is two programs.**
Multiphysics (`multiphysics.py`, `Multiphysics.pyw`) is the system simulator;
Radiation Tools (`app.py`, `Geant4Builder.pyw`) is the Geant4 project and the
NAA workspace. They share the window shell and the dialogs and no file; "What
it is" below and `ROADMAP.md` "Side track S" say what it did and what it does
not do. Track L merges next.*

*5 October 2026: **side track L is merged - the paragraph that drafts a
study.** Every draft opens with a banner, because on wording it has not seen
a draft still does something it must never do in about one sentence in five;
a line Apply will not use says "not applied"; Stop stops. What autofill does
not do is listed under the autofill gaps below, and `ROADMAP.md` "Side track
L" has the measured tables.*

*7 October 2026: **piece 2 of track S is merged - in Multiphysics a body is
edited where it is seen.** Frontend's branch, on stage 7b's M0c, by
Casper's Option A. The geometry step is three columns: the bodies, the 3-D
view, and a body panel that takes the place of Edit shape and Set contents
and asks no Geant4 material. What fills a body is chosen in the panel - the
library, a mix of your own as rows, each property with the word the backend
gives it (MEASURED, ESTIMATE, YOURS, NOT KNOWN) for the properties the
study's methods read, and a value stated as YOURS. A picked material keeps
what was measured (`picked_mixture`). The substance editor shows what a
formula reads as before Save, with its isotopes in the same window. A
layered shape is made by Multiphysics' own window, every layer empty. The
outside is a row of its own: a gas at a temperature and pressure for Geant4
to transport through, which says it sets nothing for heat. An empty body is
said before a run. A fresh start's Target is filled with the library's
light water through `picked_mixture`, where before it was an empty body for
the system model and G4_WATER for Geant4: a run from a fresh start now runs
on measured water. Showing a body changes nothing: each of the 51 shipped
model files, every body selected and every field passed over as shown,
saves the same bytes as a plain save. What it does
not do: split "CuSO4 with 5 H2O" at a mark (the reader gives counts only);
reach a custom Geant4 material's isotopes from Multiphysics (that dialog's
only opener has no caller); take a body out through `g4placement` (Delete
is still named in `tests/test_placement.py`); edit a CAD part's or a mesh's
size (shown read-only); set a heat method's surroundings from the outside
row. Its record: the branch's commit messages and
`C:\dev\split_measurements\piece2\MERGE_REPORT.md`.*

*9 October 2026: **stage 7b's M0b - the shipped studies are re-made on
measured values**, on Casper's word. Each body filled by a ready-made
material carries its name and measured values in the file (the makers save
measured; 23 of the 28 studies and 6 of the engine examples gained names).
A stated coolant flow is a load (`mass_flow`, kg/s, read by the coolant
block's `m_dot`): 08 and 15 had one the app dropped, and **15's chip now
fails its survival goal** (0.9797 pass -> 0.9138 against 0.95), as its
authors' numbers have it. A load the app does not apply is refused by name.
A mixture can state its phase (`Mixture.state_phase`): 01's fuel salt, 01's
sodium and 02's FLiBe read liquid, and a liquid's displacement damage is
withheld and said, never computed on a solid's threshold. The melting-point
limit follows a body's measured melting point: 18's aluminium structure is
judged against 925 K, not the 1700 K written for structural steel (still a
pass). 19's solar array, which stuck out of its bus, sits beside it, and
Geant4's own overlap check finds nothing. A property a method reads as a
zero that is no default is refused at compile. Every other goal verdict
holds; the moves are named in `ROADMAP.md` "M0b".*

*Order of work, reset 19 September 2026: 5c, then 5d, 6, 7, 7b (fluids), 8,
9, 10 and the breadth track; the SMR specialization waits for those.
`ROADMAP.md` has each.*

*Who works here.* [`AGENT_BRIEFS.md`](AGENT_BRIEFS.md) holds the standing briefs
for the three roles - Coder, Reviewer, Gate - and the rules they share. The one
that matters before anything else: **one writer per tree.** Whoever is editing
this working tree writes a line here, directly below, before the first edit and
removes it with the last commit:

`Tree held by: <session title> - <what> - since <date time>`

Anyone who finds a claim that is not theirs does not edit, does not commit and
does not run the suites in this folder. On 19 September two sessions shared the
tree unannounced: a review's verification runs were contaminated by a repair
going on underneath them, and a third session's roadmap edits were committed
inside the repair's commit.

### Where this is going

The app is becoming a **coupling engine, not a solver**. It keeps what it is
good at - the orchestrator, the catalogue of 82 methods, the fifteen study
types, qualification - and replaces the exchange bus underneath, so that it can
carry mesh fields between real solvers and let them own every PDE. One question
settles any design argument: *a user asks for a temperature field in a 3-D
body; who computes it?* The answer must always be an external solver or an
adopted finite-element library, never code written here.

An outside-in review set that direction on 12 September 2026, and the number
behind it is still the one to watch: compile the 27 shipped studies and count
the states the integrator advances. It is **4 to 41, median 8**. The old plan
spent eight stages adding depth inside a lumped architecture without touching
the four layers that would have to change - the scalar port, the one-line
field, the dense pure-Python core, and the bridges that reduce a solver's result
to one float. `ROADMAP.md` is the plan for changing them. The plans it replaced
were deleted on purpose; do not revive one from git history.

### Where it has got to

| Stage | What it did | What pins it |
|---|---|---|
| **0 - Clear the desk** | The app opens on the System workspace and its header says what it is; the Geant4 and NAA workspaces moved under Tools. The 20 `check_*.py` files have a runner, `tests/run_engines.py`, which skips a check only when its solver is absent and fails it when the solver is present and the check breaks. The qualification table says whether each study had anything in space to refine - 1 of the 27 does - and names the lumped-body assumption the other 26 rest on. And the old side channel stopped publishing groups of several numbers as though they were profiles | `test_front_door.py`; `test_engine_runner.py`; `NothingToRefineIsNotAResolvedMesh` in `test_qualify.py`; `NoShapeWhereThereAreNoCells` in `test_typed_ports.py` |
| **1 - NumPy and SciPy in the core** | The integrators work on arrays, with a structured sparse Jacobian wherever every domain declares its pattern, LAPACK up to 64 states and SuperLU above. The 320-cell plate went from 24.8 s to 0.60 s on the same 798 accepted and 5 rejected steps, within 9.4e-14 of the old answer; a 10,000-cell plate runs in 14.9 s | `test_sparse_jacobian.py`, which keeps the old integrators to compare against |
| **2 - Ports that say what shape they carry** | A `Port` has a rank, `scalar` or `profile`. A profile travels whole, and a wire between a profile and a number has to name its reduction or it is refused. The coupled model, every engine and the compiler publish and wire profiles, and the real OpenMC loop takes its cell temperatures on a declared wire. A review then found four contracts declared and not enforced - a field's direction, a required profile, what a residual compares, and what a reduction is given - and all four are enforced now | `test_typed_ports.py`, whose section 4 is the review's findings |
| **3 - Fields with a geometry** | A third rank, `mesh_field`: values at places on one mesh of a body, carried with the mesh. A wire between two meshes of one body carries values only by the mapping it names - `conservative`, `consistent` or `scaled-consistent`, held to what the values are - and preCICE, in WSL, does the interpolation after being measured against writing a mapper. OpenMC's heating on a 1,280-bin cylindrical mesh reaches CalculiX's 7,975 nodes of the same pin, and the ledger closes: rounding on the carry (0 to 1.2e-16 across runs), 1.35e-9 in CalculiX's own balance. A review then found three contracts the demonstration never exercised - a mesh's identity without its measures, a mapping cache keyed on an object, and a scaled carry with no integral to scale by - and all three are closed | `test_mesh_fields.py`, whose section 5 is the review's findings; `check_mesh_exchange.py`, with the real solvers |
| **4 - Stop reducing in the bridges** | A bridge hands back the field it computed, and a study names which number of it a question wants. CalculiX returns the stress tensor, von Mises stress, strain, displacement and temperature at every node of the deck's own mesh; OpenFOAM a field at every face of a patch, and - two participants coupled by preCICE, stage 7b - in every cell of one; OpenMC a flux and a power density on their mesh bins, a profile's uncertainty from the tally over the whole body or a stated bound, and a temperature on someone else's mesh onto its transport cells. A goal's `reduce` - `max`, `volume_mean`, `surface_mean(face)`, `probe(x, y, z)` - becomes a block after the field; a probe is a one-point carry through preCICE. On a pressurised tube a probe mid-wall is Lamé's stress to 0.51 % and `"reduce": "max"` sits in the study file | `test_reductions.py`; `check_calculix_field.py`, `check_openmc_fields.py` and `check_openfoam_couette.py`, with the real solvers |
| **5 - One finite-element backend** | scikit-fem, adopted as `g4fem`, is the one copy of the operator that heat, matter and a current share. The conduction bar, species transport and a current through a body were three hand-written discretisations; they are one `Operator` on the stack the temperature is solved on, with the same numbers to rounding in every case their tests build (1.3e-13 in any heat case, the step counts held) except two that were wrong - a tube's radial resistance 28 % low, and matter crossing a curved body on an approximation the heat never used. The same operator runs on tetrahedra: exact on a linear field, second order on a tube, on the app's own integrator, and CalculiX's answer on the same mesh to the seven figures it prints. A review then found two defects in a solid's boundary - a face that reported only what crossed it on the way to a free state, and two faces holding one node at whichever value was named last - and both are closed; a saved study now reaches the backend in three dimensions through `meshfem`'s `backend` option | `test_fem_backend.py`, whose section 5 is the review's findings; `domain_snapshot.py` against the code before; `check_fem_calculix.py` and `check_fem_study.py`, with the real solver |
| **5b - Retire the side channel** | A shape travels on a profile wire and nowhere else. The conduction bar takes its heating shape on `q_in.profile`; a system draws the shape's wire beside every number whose two ends both have one, so a hand-built or previously saved system keeps its shapes; the compiler wires an engine's shape to the model where its surrogate carries the number, from the same engine. Between calls the shape is scaled to the surrogate's number, so the two stay one answer. Doing it found the number and the shape coming from different engines when two produced one quantity in a body - 2.03 K at a hot face - which is closed | `test_explicit_shapes.py`; the review suites, moved onto the port with their assertions unchanged |
| **5c - Ship the first coupled study** | `studies/28_coupled_pin.json`: OpenMC's heating of a UO2 pin on 1,280 bins of its own, carried by preCICE onto 7,975 nodes, solved by g4fem, and the temperature back onto OpenMC's eight transport cells, looped until the change is within twice the measured Monte Carlo floor - 3 sweeps. It runs from the app, both balances at rounding, the path checked from what each solver was handed; CalculiX agrees at every node to 5e-4 K. Measuring it found three defects in the coupling loop itself (relaxation that reached no one, a residual iterated as though it were an answer, an amount converged on its emptiest bin), and a fourth once relaxation reached anyone; and that the app dropped a study's named solvers on every re-resolve - 14 of the 16 engine examples ran a different study | `check_coupled_study.py` and `check_qualified_coupled.py` with the real solvers; `test_coupling_loop.py`; `test_coupled_study.py`; `indicators.py` |

| **5d - A saved study reopens as saved** | Resolving a study that is already resolved changes nothing. Reading a file is what keeps it - by the app's Open, a script or a test alike - and the pin mark is written back as read. An empty `where` is every body in the resolver too; what a file's domain reads and the file left unfed stays unfed, held for the domain that reads it so a later goal on the same quantity is still worked out, and said by name; an answer is kept as its record, or its going is named; an edit undone is undone. One re-resolve gave back 17 of 44 files by what would run, and gives back 44; `Study.load` then resolve gave back 1, and gives back 44. It could not mend the recommender picking what the compiler refuses: 13 measured cases go to stage 6 as a failing target | `test_reopen_sweep.py`, which breaks the resolver 29 ways before it trusts the sweep, and `test_reopen.py` |
| **6 - A real part, a face, a run; two bodies that touch** (its milestones 4 to 6 are parked as 6b) | `g4cad` is the contract for a CAD part: gmsh's OpenCASCADE kernel imports it, in the unit the file declares, and a face's name is kept by what the face is - type, area, centre and box, matched among the body's own faces - never by a tag, so an edit elsewhere moves no name and an edit of the face refuses it by name. Import part, Name faces and Combine on the geometry page; the part's file is referenced, never copied, and its digest is its identity. Every mesh leaves a record against its geometry - volume enclosed, each named face's area, gmsh's element quality. A file of several solids is several bodies, the face two share stated once as `A\|B`; they solve as one conformal system under both backends, each body's balance its own elements' account of the shared face. A hollow cylinder from a STEP file sits within 1.25 % of its closed form at every node; the two-slab wall's shared face reads 312.107 K against 312.121. Study 11's refusal (touching boxes with no stated face) is mended; 15 gradient-stress refusals remain for milestone 4 | `test_cad_parts.py`, `test_cad_gui.py`, `test_cad_assembly.py`; `check_cad_part.py` and `check_cad_assembly.py` with the real solvers; the reopen sweep, which now breaks the code 33 ways |
| **6b - The rest of the geometry loop** | The recommender resolves, compiles and goes back on a method of its own choosing that the compiler refuses as unfit, in the one body that refused it; a refusal says its kind where it is raised, and a seeded zero means what the catalogue's words say. One geometry, two descriptions: OpenMC's cells measured against the body (study 28's slices agree to -0.066 %), a mesh's deficit published as `mesh_deficit`, DAGMC measured and not adopted. A body is solved where it is placed, two files placed to touch are meshed as one, and a body described once is placed by a rule and solved as its instances - the tube bank's nine tubes each within 1.54 % of its own closed form. Every name a study states is held to one rule where every compile starts, and a body an engine names that holds no matter is refused, not left out of the solve | `test_go_back.py`, `test_seeded_defaults.py`, `test_placement.py`, `test_repeat.py`, `test_review_stage6b.py`; `check_two_descriptions.py` and `check_tube_bank.py` with the real solvers; the reopen sweep, which now breaks the code 43 ways |
| **7 - Field-aware results, goals and criteria** | A goal on a field reaches what can answer it, or asks: a goal's number of a field that nothing publishes as one is refused where the compile wires it, the go-back reaches that step, and what is left is an open question of kind `field` naming what would answer; a goal on where a body is asks what moves it, and no PID arrives that nobody chose. `max`, `min`, a face's, `fraction_above` and `volume_above` publish where, how many places tie, and the bracket a share carries, from one copy of the arithmetic in `g4meshfield`; a criterion reads how long a value stood beyond it. Study 28 says where its hottest place is - 1288.24 K on the axis at z = -10.7 mm. `converge` reads a ladder's h from the mesh made: the pellet states 1433.96 ± 11.22 K, which holds the closed form's 1426.31 K. A mesh crosses to a worker and back in a VTKHDF file beside its JSON (`g4wire`), and the ceiling is measured: `g4fem`'s direct solve is the first wall, between 3e4 and 1e5 points - the DOLFINx trigger | `test_field_goals.py`, `test_field_questions.py`, `test_wire.py`; `check_field_questions.py` and `check_wire_container.py` in the solver tier; the reopen sweep, which now breaks the code 52 ways |

Every stage ended with all 27 shipped studies giving the same numbers as the
code before it, compared exactly rather than to a tolerance - the method is now
`tests/study_snapshot.py`. Stage 5c added the 28th, and the 27 stayed
identical. Stage 6b withdrew one recorded signal: study 07 had published its
electrolyte's yield margin as NaN in every sample since it shipped - no yield
strength behind it - and from `ff9a0fd` publishes none (M1's second review,
R2). From there the baseline for 07 is the earlier snapshot less that one
signal, and `compare` names any signal that is not a number. Stage 7 added
four signals to study 28, where its largest temperature is and how many places
tie, and moved none. Each stage's
section in `ROADMAP.md` records its measurements and the corrections that doing
it made to the plan.

The indicators moved at stage 5c, and not before. Stages 0 to 5b changed what
the core *can* carry - two real solvers agreeing about one body across two
meshes, the whole field handed back, one finite-element assembly that also runs
in three dimensions - and no shipped study asked it of them. Study 28 does. The
first indicator is restated so that it can see an engine: **2,502 unknowns
solved** in study 28 - one model state and the 2,501 free nodes of the mesh
meshfem solves on, OpenMC's tally bins beside the count and not in it - where
the old count, states only, is still **41** (`20_ev_crash`). The second reads
**1 of 28** shipped studies with an external solver. `python tests/indicators.py`
re-derives both. They moved by one study; the next stages are measured by
whether they keep moving.

### Visual output (18 September 2026)

Not a roadmap stage: work beside the stages, asked for directly, on the output
end of the pipe that stages 2 to 5 rebuilt at the input end. A run recorded
profiles, mesh fields, conservation residuals, the coupling residual at every
boundary and the provenance of every solver - and showed two of those things.
The pellet in `meshfem_fem_study.json`, solved on 4,665 tetrahedra, arrived on
screen as two numbers. [`VISUALS.md`](VISUALS.md) is the full account; this is
what to know before touching it.

| Module | What it is |
|---|---|
| `g4viz.py` | Every figure, as a function of data returning SVG, plus the arithmetic under them: the colour ramps, scales, the marching-tetrahedra cut, the outer shell with a back-face cull, the volume histogram, and `as_scalar` for fields with several numbers per place. No tkinter, no dependencies; runs headless |
| `g4viewui.py` | The same figures on a `tk.Canvas`: `MeshView` (drag to turn, cut on any axis), `ProfileView`, `CarpetView` (a profile's whole history, time across and position up), `QualityView` |
| `g4vtk.py` | `.vtu` per instant and a `.pvd` that plays them in ParaView; profiles and signals as CSV. Every number is written with `repr`, so it reads back exactly |
| `g4report.py` | One HTML file per run with every figure inside it: how the run went, what produced the numbers, the goals' answers, each field, the coupling, the balances, the messages |

In the app, the results step is three tabs on the one time bar - **Playback**
(what was there before), **Fields**, **How it went** - and two buttons,
**Report...** and **For ParaView...**. `g4sysui` now takes its ramp and its
eight line colours from `g4viz`, so the 3-D tint and a slice of the same body
are one colour for one number; they were two ramps before.

**The colours changed, visibly and on purpose.** The old line colours put moss
beside ochre, a pair at dE 2.9 under simulated protanopia - one line to a
red-green colourblind reader - and the old heat ramp was a rainbow. The
replacements were computed and checked with a validator, not chosen by eye;
the numbers and the command to re-derive them are in `VISUALS.md`.

How it was checked, beyond `tests/test_visuals.py` (67 checks, no solver):
every one of the 16 engine studies was run on this machine and written out as
a report and a ParaView folder - 15 without error; the sixteenth is item 17
under "What is not done", and fails inside OpenMC before anything is drawn. The
real app was driven to the results step and screenshotted with the fuel
pellet, a lumped study (`01_msr`) and CalculiX's pressurised tube (53,180
tetrahedra), whose cut shows the stress highest at the bore and falling
outward, as Lame's solution says. That driving found defects the unit checks
had not - a body drawn upside down, a far face showing through a near one, a
slider that fired before its view existed, a field drawn and exported twice,
and numbers clipped off a colour bar - and each has a check now.

**One thing about how it landed.** Commit `8f96893` ("Stage 5"), made at 00:31
on 18 September while this was half done and Codex was running, swept in the
half-finished `g4interview.py` and `app.py`, which import and pin the new
modules, but not the modules themselves, which were untracked. That commit does
not start from a clean checkout. `5541841` ("Visual output"), which carries the
modules, repairs it. That commit was made from the working tree by a review
pass, which also found and fixed two defects in this work - the share of a body
over a limit counted from its cells rather than from histogram bins, and CSV
numbers written exactly - both pinned by tests. The commit after it adds
fields with several numbers per place (invariant 67) and the checks on text
that runs off a figure.

### What is next

**Stage 9's M2 is closed** (17 November 2026, on Casper's word): the
comparison of the 15-cent free run against KRUSTY's measured curves. Its
record stays outside the tree, in `C:\dev\stage9_measurements\m2`, its set
by hash in `ROADMAP.md` "Stage 9" (M2) and in Gate's close record
`GATE_M2_CLOSE_RECORD_v3.txt`. Not opened, each waiting for Casper: the
extension of MUST 4's probe read to the variants, and what stage 9 does
next.
*(17 November 2026: the variant extension was not opened; stage 9's
second half is open - the heat-pipe loop (M3), the three differences (M4),
the 30- and 60-cent runs (M5).)*
*(17 November 2026: after the close, MUST 6's u_input,rho was found missing
from M2's table and made good; see ROADMAP's M2 bullet.)*
*(29 November 2026, on Casper's word: stage 9 is closed on M2-M5, its
records Gate's `GATE_M3_SC2_RESULT_RECORD.txt`,
`GATE_M3_S4B_RESULT_RECORD.txt`, `GATE_M3_HP7_SET_ASIDE_RECORD.txt` and
`GATE_M3_SC2_RUNS_DELETE_RECORD.txt` (M3), `GATE_M4_CLOSE_RECORD.txt` with
its ERRATA_1 and ERRATA_2 (M4) and `GATE_M5_CLOSE_RECORD.txt` with its
ERRATA_1 (M5), under `C:\dev\stage9_measurements`; stage 9b is opened as
planned (`ROADMAP.md` "Stage 9b"). Its first question is M3's standing
gap, the undershoot U* 657 W against the text's 150 W: what form change
outside the named suspects reaches it. ROW 5a's excursion was ABOVE on
SC-2's run (e5 33.0 K against "about 16 C") and WITHIN on S-4b's run
SC2_A2_H4 (e5 23.50980072282664 K).)*
*(2 December 2026, on Casper's word: stage 9b is closed, its records
Gate's `GATE_S9B_REFL_RESULT_RECORD.txt`, `GATE_S9B_NODEB_RESULT_RECORD.txt`,
`GATE_S9B_NODEBB_RESULT_RECORD.txt` and `GATE_S9B_FIG10_READ_RECORD.txt`,
under `C:\dev\stage9_measurements\s9b` (`ROADMAP.md` "Stage 9b"). The
model of record is SC2_NODEBB at `89cac30` (Form B''). The open core
findings are carried, each a finding from code lines, to be diagnosed
read-only first, their answer files under
`C:\dev\stage9_measurements\ui_limits`: F-1 HeatLumped / stack_1d double
contact (`GATE_UI_AI_FILL_AND_G1_G7_ANSWER.md`); F-2 quoted_in's head
(`GATE_UI_QUOTED_IN_ACK_MSG.txt`); F-3 heat.lumped reads no stated
interface (`GATE_UI_CAD_CONTACT_ANSWER_MSG.txt`); F-4 gmsh cuts the
process PATH (`GATE_UI_GMSH_PATH_ANSWER_MSG.txt`). What follows 9b is
Casper's word.)*

**Stage 9's M1 is done** (1 November 2026, closed on Casper's word): a
live OpenMC on the clock - its heating shape live every 60 s of model time
(Form 1), k checked live at seven points (Form 2), in the free run on
`045bcd7`. Its run of record is whole in six segments and its reader says
1,892 ok, 0 FAIL; the k checks hold at all six informative points. The
record is in `C:\dev\stage9_measurements\m1\m1_5\step4\rec`, its set by
hash in `ROADMAP.md` "Stage 9" (M1) and in Gate's close note
`C:\dev\stage9_measurements\m1\m1_5\GATE_M1_CLOSE_MSG.txt`, with the
items it carries by name. One of them is M1-F3: with Cantera present,
`CanteraKinetics.claim` refuses reopen_sweep's `+goal` row for
`cantera_study.json` - every sweep of record ran without Cantera - a stage 9
defect with its own pair, after M1. **Next is M2, the comparison** against
KRUSTY's measured curves, its plan first (`ROADMAP.md` "Stage 9").
*(17 November 2026: M2 is closed, above.)*

**Stage 8 is open** (17 October 2026, on Casper's go). Its four milestones
are done (M3, 24 October 2026). Casper answered its "Done when" on 25
October: it closes with OpenMC answering by files, and a live OpenMC on the
clock is stage 9's first named milestone, its cost probed first (`ROADMAP.md`
"Stage 8", below M3). The flagship is the
KRUSTY heat-pipe microreactor's warm-critical experiments, chosen first as
stage 9's measured data (`ROADMAP.md` "Stage 8" and "Stage 9"). The plan and
Gate's answer, conditions C1-C10, are in `C:\dev\stage8_measurements`
(`STAGE8_PLAN_LINE.md`, `GATE_PLAN_ANSWER_8.md`; the state in
`GATE_STATE_8.md`). Its milestones: M0 the model-beam refusal and the
baselines; M1 the transport geometry following a displacement field; M2 the
KRUSTY core from the open papers, untuned; M3 the 15-cent free run on one
clock. The comparison against the measured curves opens stage 9.
*(1 November 2026: stage 9 opened with M1, a live OpenMC on the clock, on
Casper's answer of 25 October; the comparison is its M2.)* The papers' text
stays outside the tree (CC BY-NC-ND).

**Stage 7b is closed** (17 October 2026, `15fa1dd`; `ROADMAP.md` "Stage 7b"
marks its "Done when" met by name: the field half by M2, the network half by
M3; Gate's audit holds, `GATE_AUDIT_7b.md` in `C:\dev\stage7b_measurements`,
and Casper closed it). Stage 8's planner reads first what it hands on, beside
the gaps below ("Stage 7b's close"). Study 29 is not shipped; whether a 7b
example becomes it waits on Casper.

**Stage 7 is done** (4 October 2026, `37fa4ba`; `ROADMAP.md` "Stage 7" has
its measured table; Gate's audit holds, `GATE_AUDIT_7.md` in
`C:\dev\stage7_measurements`, and Casper closed it). The next is **stage 7b -
fluids that are a field, and fluids that are a network**, its plan set going
by Casper at the close and sent to Gate first. What stage 7 hands it, by name
in the roadmap:

- **A saved run's fields.** A run written to disk with its field snapshots,
  read back by the results page, the report and the field questions, in
  `g4wire`'s format with its writer and reader. Stage 7 keeps snapshots in
  the run (`Result.fields`) and on the wire only.
- **The mesh classes, and validating a mesh on every read.** With its arrays
  in their own file, a mesh crossing to a worker and back at 1e6 points still
  takes 52.1 s, and five snapshots stored through the same classes 64.5 s: of
  the parent's 26.0 s read, the mesh's validation is 16.6 s and building the
  field 3.7 s. `g4meshfield` is the standard library only, imported by a
  worker with no NumPy; whether a mesh already validated is validated again
  on every read is 7b's plan's question. Stage 7 weakened no validation.
- **`series_for` as a keyed lookup**, where two engines answer one quantity
  in one body - 7b's interface temperature.
- **DOLFINx's trigger is written, not pulled**: `g4fem`'s direct solve passes
  a minute between 3e4 and 1e5 points.
- **Comparing two runs at a place, on one mesh** (Casper, at the close):
  with the saved runs, where two runs first exist side by side.
- **A limit the user states** (Casper, at the close): 7b's plan includes a
  place on a goal for one. A draft from a paragraph names such a limit and
  cannot apply it (track L, `C:/dev/llm_measurements/own_limit_probe*.log`).
- From Gate's audit: `g4volmesh.extremes` still answers "where is the
  maximum" inside one bridge's worker (`g4native.py:2771`), outside a goal's
  path; and 7b's start tier log is taken on a clean export, where
  `openmc_profile` prints 1.78e-15 W. It prints that or 0 W run to run, on an
  export and in the tree alike; the comparer's residual rule reads both as
  "below 1e-12 W".

What 7b did with each (17 October): a saved run's fields - done (M1a, with
M1c's limits and M1d's doors); the mesh classes - Way 1 done (M1b), Way 2 out
(C1), the parent's own and pickled meshes still checked whole; `series_for`
keyed - not needed in 7b (M6: 0 of 119 / 0 of 899), stage 8's by name;
DOLFINx's trigger - unchanged, not pulled; two runs compared - done on one
mesh (M1c), two meshes stage 9's; a limit the user states - done (M1c, track
L's C3, M1d); `g4volmesh.extremes` - not due in 7b (ruling 28), the first
stage-8 commit touching `solve_meshfem`; the start tier log - taken.

And beyond 7b: comparing two runs at a place is stage 9's on two meshes (a
mapping); a NeedsInput refusal and a field question are two doors, side by
side in the roadmap, for stage 8's opening to unify if its flagship needs it;
a PID's setpoint question still names the first body it claims (stage 10).

**Stage 6b is done** (24 September 2026, `0470da0`; `ROADMAP.md` "Stage 6b"
has its measured table).

Stage 6b's three pieces, as built, and what each hands on:

- **The recommender resolves, compiles and goes back - built, as stage 6b's
  milestone 1.** The resolver asks the compiler's model step of what it
  adopted and goes back on a method of its own choosing that cannot mean
  anything there; the 15 cases that were `D3_REFUSED` in
  `tests/reopen_sweep.py` compile, and the 14 refusals that are the user's own
  answers stay refused, each asserted by its words (`USER_REFUSED`). What it
  does not ask - anything a compile refuses after the model step - is handed
  to stage 7 by name in its roadmap section; stage 7's plan still answers
  first, to Gate, whether it touches how a goal reaches a method.
- **One geometry, two descriptions.** A record of the relationship between a
  body's mesh and its constructive-solid description, the faceting deficit
  published so a criterion can name it (study 28's pin's mesh encloses 1.642 %
  less than its cylinder - a `mesh_deficit` of +0.0164 - recorded
  beside the mesh, not reconciled - it falls as h^2 and curvature sizing buys
  nothing), and DAGMC measured against writing CSG, in a throwaway conda
  environment in WSL that is not `omc`. *Latest: the opening of stage 8,*
  beside the transport geometry following a displacement field, which moved
  there first. Built as 6b's milestone 2: the volume OpenMC measures is a
  separate run before the transport, and study 28's k is the same to the five
  decimals its checks print and within 2.5e-14 at full precision, OpenMC's
  own scatter; what shows the step cannot move k is the route - the
  transport's model.xml is byte-identical with and without it. And the
  results page reads a goal by the study types' own `series_for`, not a
  copy of its own (M2's first review, X1).
- **Repeated geometry, and a part's place.** A part described once and placed
  by a rule; a tube-bank example. The accessor move is done (`c7f28de`,
  milestone 3a: every reader of the volume list goes through `g4placement`, as
  written or as placed; since stage 7b's first commit a writer that adds a body
  does too, through `g4placement.add_described`, and the contract test sees a
  `setdefault("volumes", ...)`; the geometry page's five adders go through the
  door since piece 2's merge, and its edits through `replace_described`), and **a part's place** with it (milestone 3b): a body
  is meshed where it is placed - its `pos` up the mother chain and a stated
  `rotation`, one reading in `g4cad.placement`, which the imported part, a
  recipe's operand and a repeated instance all ask. A body that touches
  nothing is meshed in its own frame and its mesh moved by gmsh's own
  transform, so its answer and its `mesh_deficit` are the same wherever it
  stands; one that touches another is placed by OpenCASCADE and fragmented
  with it, and parts of separate files are meshed as one that way. What cannot
  honour a turn refuses it by name, and an OpenMC connection refuses a body
  placed away from its own origin until the transport geometry is described
  from the app's own (stage 8). And **repeated geometry** (milestone 3c): a
  body states a `repeat` - a grid, a ring about x, y or z, or a list of places
  - and is then a description; the study solves the bodies it places,
  `Tube#1` .. `Tube#9`, each with its own name, place, mesh record and answer.
  The geometry's volume list does not grow with the count; the tube bank's
  file states its held pairs, answers and goals once per instance, and its
  matter once, on `Tube`. An instance takes its description's stated matter,
  key by key beneath what its own entry states (`g4regions.INHERITED` lists
  the keys), and a save writes the matter back as stated, once; a load, a
  held value, an answer or a goal is never inherited (a held pair stated once
  for all is stage 8's question). A body an engine names that nothing gives
  matter is refused by name at compile (`g4study.
  engine_bodies_without_matter`): an engine is handed only the bodies that
  hold matter, and one it named with none had been left out of its solve.
  The instances of a description solved alone are one mesh moved to each
  place by gmsh; what touches is fragmented and meshed as one where the face
  is stated, and refused by name where it is not. Every name a study states is
  held to one rule where every compile starts (`g4study.names_refused`),
  every engine setting read as that engine reads it: a repeated body's own
  name is its description, not a body, and is refused pointing at its
  instances, and a body's name written with `#` is refused. At most 49 bodies
  placed by a study's rules, all rules together (bodies written by hand are
  not counted) - measured: 49 tubes of the tube bank run in 84 s, where study
  28 runs in 100 s, and 100 take 328 s and 1.8 GB, most of it spent asking
  each whether it touches any other; stage 8's ring of 8 to 12 sits far under
  it. The tube bank,
  `examples/engines/tube_bank_study.json`, and three tubes in a plate's bores
  are held by `tests/check_tube_bank.py`. And every `energy_balance` meshfem
  publishes is scaled by the gross flow now (`g4native.energy_balance`,
  ENGINE_INTEGRATIONS says how): a body heat runs through with nothing
  released in it had published 1.0. A body's own account among several is
  counted by its own elements alone, its held faces too, so its one mismatch
  is its gradient's across the faces it shares - which closes far slower than
  the mesh size where a shared face meets a held face or a re-entrant edge,
  as stage 8's pipes in a core will (review 8, B3). *Latest: stage 8's
  opening if the flagship has repeated parts or more than one file - which
  the candidate flagship (a heat-pipe microreactor, a ring of heat pipes
  around a core) does; otherwise the breadth track.*

**Who measured stage 6's solver numbers.** Reviewer ran no solver in any of
stage 6's four reviews: every CalculiX number in the stage has one measurer,
Coder, plus Gate's two CAD checks (`cad_part`, `cad_assembly`). A stage with
solver-side changes asks Reviewer for at least one re-measurement of the
solver tier, arranged with Coder so that only one heavy run is on the machine.

One rule from stage 5d stands for all of it: **a new kind of record in a study
file has to be classed in `reopen_sweep.py` as stated or derived in the commit
that adds it.** The sweep fails every column of a file with a top-level key it
does not know; a named face and a stated interface are STATED KEPT.

What stages 7 and 7b take from part A: the per-body mesh record, keyed by
`g4meshfield.Mesh`'s identity rule, in a run's provenance; and the interface as
a named face geometry in one place - `geometry["interfaces"]`, its name the two
bodies' names sorted and joined by `|`, its two sides and its faces stated
once - which `Body.face_mesh` gives as a surface mesh of its own geometry, so
the two bodies' cuts of it are two meshes of one object. A value crosses it by
`linear-cell-interpolation`; an `rbf` map of a face is refused, because
preCICE's stops without a message on points that lie in one plane.

Linear elasticity stays with CalculiX. This backend solves a scalar operator; a
vector one is a different assembly with its own boundary conditions, stage 8
already names CalculiX for thermomechanics, and nothing goes in process for it
until a scenario asks.

The catalogue (82 methods), the study files (28, the 28th unfrozen by stage
5c) and the bridges (6) are frozen until stage 8 ships; `ROADMAP.md` says why. Stage 3 added one catalogued
quantity, `transfer_balance`, and stage 4 one more, `stress`, the tensor; neither
added a method, and preCICE is a mapper, not a bridge. Stage 5 added no
quantity, method or bridge; scikit-fem is a library the app's own domains are
assembled with. Stage 6b added one quantity, `mesh_deficit`, derived and
approved at its milestone 2, and no method, bridge or study file. Stage 7
added none of the four; three engine examples, and h5py as a dependency of
the app's Python and of any worker whose wire can hold a mesh.

### What the next stage has to keep true

Stages 0 to 5b established these. Each is an invariant further down, 47 to
65, 70 and 71, with its reasoning; this is the short form.

- **A new kind of value is a new `Rank` class** in `g4system.py`, never a special
  case in the code that moves values. The mesh field is exactly that.
- **A contract is enforced on the value, not only on the declaration.** Until
  the review of stage 2, two ports agreeing about a direction said nothing
  about the field between them. A mesh field's frame and support get the same
  treatment: held to the port where it is published, consumed and recorded,
  and compared between iterates.
- **Several slots are not cells.** A defect pair, a neutron population and its
  precursors, a membrane's gating variables: each is several numbers in one
  group, and laid out along a depth each makes a profile that looks right and
  describes nothing. `CoupledModel.bodies_in_cells()` is the only test.
- **`g4engine`, `g4blocks` and `g4system` import without NumPy.** A solver worker
  imports them under the solver runtime's own Python, and Ubuntu's has none.
- **Nothing a block advances is kept unless the step is committed.** Sparse
  Jacobians and typed ports were not allowed to open a path around that, and
  neither is a mapper.
- **Verify the path, not only the result.** Stage 2's first OpenMC run matched
  to the last digit through a wire it never used. An unused path produces
  identical numbers too; confirm which wire actually carried the value.
- **Take the baseline from the old code.** Before changing anything, export the
  last commit and snapshot it, then compare exactly afterwards. "Nothing
  changed" is either a measurement or not a claim at all.
- **Values cross between meshes only by a mapping the wire names**, under a
  constraint held to their kind, and every carry records its residual. An
  amount that feeds a field solve is carried `scaled-consistent`: conservative
  is exact and lumpy, and lumps of heat are hot spots.
- **One mesh per body per engine, decided in the app**, sent to the worker and
  solved on as given. An answer or an iterate on another mesh is refused.
- **preCICE maps; the orchestrator keeps the clock.** Nothing imports preCICE
  on this side, and without it a mapped study is unavailable, not wrong.
- **A value is a value, and a cache is keyed on content.** Meshes and mesh
  fields cannot be changed once made, a mesh's identity is everything a value
  on it depends on, and anything remembered about a field is keyed on its
  digest, never on the object. Stage 4's bridge outputs inherit all three.
- **A bridge hands back the field; the study names the number.** The number
  beside a field is the field's own - an amount's sum, a value's mean by
  measure - made by the app. Any other number is named on a goal or a wire, and
  a goal on a value on a mesh that names none is refused.
- **A value at a place is preCICE's to interpolate.** A probe is a consistent
  carry onto one point. Writing the interpolation here is the tripwire.
- **An uncertainty carries its covariance or says it is a bound.** A sum of
  Monte Carlo bins takes the deviation of a tally over the whole of them;
  without one it reports the bins' deviations summed, and says so.
- **A reader that holds cells takes a field where it arrives.** It averages the
  field onto its cells by its own geometry, and a map into it is refused.
- **A discretisation has one copy, and its element is scikit-fem's.** Heat,
  matter and a current are `g4fem`'s operator with different coefficients; a
  domain states coefficients, capacities and faces, never a conductance or a
  volume. A stack is laid out where a shell conducts straight, so a linear
  element is the exact shell. Writing an element matrix here is the tripwire.
- **A face reports its reaction, and a node held twice is refused.** What
  crosses a held face is the whole row of the operator at its nodes, so heat
  running straight from one face to another is counted; two faces meeting at a
  node hold it at one value or say which two they wanted.
- **Reassembling a discretisation is measured to rounding, and anything that
  moved more is named.** `tests/domain_snapshot.py` against the code before,
  each difference against the signal's own peak, with the step counts held.
- **A shape travels on a wire.** Nothing finds a distribution behind a number
  by following its wire back or by asking whoever produced it; a system draws
  the profile wire beside a number whose ends both have one, and where a
  surrogate carries an engine's number the shape comes from the same engine,
  scaled to that number between calls.
- **A loop iterates what it hands on** (stage 5c). An engine asked at a
  coupling boundary - every step, before the clock or after it - publishes its
  held answer; relaxation reaches every partner; an engine's first answer is
  taken whole at every rank; and when a loop accepts, the last raw answers
  become held, so the port, the record, the shape and the number the model
  reads through the surrogate are one value.
- **A conservation residual is recorded, not iterated.** Decided by the
  catalogue's `balance` flag on the port's quantity, never by its name: kept
  every answer on `Result.sweep_balances`, left out of the loop's test, never
  blended, still in `Result.balances`.
- **An amount on a mesh converges on the fraction of it that moved; a value on
  its worst place.** Measured reason: at 2.4 million histories the worst of
  1,280 Monte Carlo bins moved 5 to 9 % between runs where 1 % of the watts
  did. The profile rank keeps its worst cell for amounts too - an asymmetry
  kept on purpose, since a profile's few cells each carry many scores. A loop
  whose only mesh iterate is an amount has no worst-place guard.
- **A study runs as it was saved.** An engine use the file or the user named
  is pinned, kept through every re-resolve with the numbers stated for it, and
  claims what it produces; an engine a method brought in goes with the method,
  edited or not, and while the method stays its edited usage compiles. A
  quantity whose writers nothing reconciles is refused at compile, in the
  review page's words: a value with two writers; an amount (heat) from two
  engines, or from the model and an engine where an engine reads it. Only the
  model adds - its sources to one engine's surrogate.
- **Resolving a study that is already resolved changes nothing** (stage 5d).
  What a file states is kept by whichever door it is read - `stated`, a mark
  set in `from_dict`, never written - and only what the resolver adopted is
  worked out again. An empty `where` is every body. What a file left unfed
  stays unfed, held for the domain that reads it and said by name. What is
  held is decided by the study as it stands, never by the path to it: an edit
  undone is undone; a body the user names by hand is theirs; saving is the
  moment of statement. What goes is named in the resolve in which it goes.
  `python tests/reopen_sweep.py` measures all of it on every shipped file.
- **What a machine lacks is named before anything runs** - a solver, gmsh, or
  preCICE behind a mapped wire or a probe - and a trial that cannot run says
  which.
- **A connection states what its model takes for granted** (`"assumptions"`),
  and the number carries it out beside the domains' own.
- **A boundary has one contract whoever solves it.** Two held faces meeting at
  two values are refused, or settled by a stated precedence, in the bridge
  before either backend runs; a steady solve with nothing fixing a part of the
  body refuses rather than answering. Stage 6's painted faces and imported
  parts arrive on exactly this path.
- **A face's name is kept by what the face is** (stage 6): OpenCASCADE's type,
  area, centre and box, in metres, matched among the body's own solid's faces
  to 1e-9 of the part's size - never a gmsh tag, which an edit anywhere
  renumbers. A name whose face is gone, or fits two, is refused by name; two
  names claiming one face are both set aside. `g4cad` is the only place that
  knows any of this.
- **A part's file is referenced, never copied, and its digest is its
  identity.** Absolute in memory, relative in the file when it sits by the
  study (`g4cad.resolved` at load, `g4cad.written` at save). A part whose size
  is no longer its record's is refused with both numbers; one merely saved
  again runs with a note. Part files are `-text` in `.gitattributes`: a line
  ending is a different part.
- **The unit is set before every import.** gmsh writes every STEP as
  millimetres and OpenCASCADE's target unit outlives a gmsh session; a BREP
  gets its unit through the STEP translator, never `dilate`, which turns
  planes and cylinders into B-splines.
- **A file of several solids is always seen fragmented** - by the importer,
  the painter and the mesher alike - because fragmenting splits faces and
  gmsh keeps no lineage for them. An interface is stated once; a derived name
  is never written, and is the sorted body names.
- **A solver's set names are numbered, never spelled from a user's name.**
  `Hot` and `hot` were one set to CalculiX, which ran and gave neither its
  value. The user's name travels in a comment.
- **A mesh's record is made where the mesh is** and travels beside it; made
  at the receiving end it compares the mesh with itself.
- **Each description of a body is measured against its geometry, every run,
  where it is made** (stage 6b, M2). OpenMC's cells by OpenMC's own volume of
  them (`described_twice`, cached under the model file's digest, apart from
  the transport's random numbers), a mesh by the volume its elements enclose
  (`mesh_against_geometry`); "they agree" only when resolved - sigma under
  0.3 % of the volume - and within three sigma. A `volume_tolerance` stated on
  a connection refuses beyond it; with none, past 1 % is said. A mesh's
  shortfall is published per engine mesh, never per body, as `mesh_deficit`,
  and a goal on it that two engines would answer is refused naming both
  until stage 7 lets a goal name its mesh.
- **What the resolver adopts, the compiler takes - unless it asks for an
  input** (stage 6b). A resolve walks copies of the study, asks each the
  compiler's own model step (`g4compile.refusal`, the `_model_step` every
  compile starts with), and sets aside a method of its own choosing that the
  step refuses as unfit for a body - in that body alone, which then gets a
  domain of its own - and walks the study itself once. What a refusal is, is
  said where it is raised: `g4system.Unfit` (the method cannot mean anything
  in this body) or `g4system.NeedsInput` (something nobody gave); whose, by
  the object (`g4domain._said_by`); never by its words. Only `Unfit` is gone
  back from, in a claim or a check alike. A check asks whether its method can
  fit a body before it asks for an input about it: asked the other way round
  (a contact's partner, of a body solved as one temperature), the input was a
  question whose answer met the same refusal, and whoever gave it then owned
  a method that could not fit (M1's second review, R1). An input asked for is
  the user's to give and stays the compile's to say; so is any refusal that
  says neither,
  and one of what the file or the user chose in a body they chose it for - a
  body the resolver extended their domain to is the resolver's. What the
  machine lacks (`Unavailable`) is never gone back from, and a resolve that
  could not ask says so. Not asked at resolve time: what a compile refuses
  after the model step (an engine block, a wire, `_check_one_writer`,
  `validate`, a goal's reduction), and a refusal of the file's own domain
  that a choice of the resolver's elsewhere caused (11_heart's inventory per
  cell, six goals) - stage 7 inherits both by name. A capability is split
  between bodies only there, on the go-back's path, and the split is said:
  "<body> is now computed separately from <bodies>". A new refusal on the
  model step's path is raised as one of the two kinds or left plain on
  purpose, and `test_go_back`'s checked list (`ON_THE_MODEL_STEP`, found from
  the source by `tests/refusal_paths.py`) fails until it is listed with its
  class.
- **What every door seeds is what nothing stated is** (stage 6b, review N1).
  The resolver, the chooser, the method dialog and Add phenomenon write every
  catalogue default into a domain. A parameter whose words give its zero or
  its blank a meaning is read that way where it is used (`Domain.stated_or`
  for a number); a parameter whose words say "blank" defaults to a blank; a
  constant a stress needs that neither the method nor the material gives is
  asked for; and a number with no meaningful default - a controller's
  setpoint, a switch's or a trip's limit - is declared with none, in words,
  and asked for by name (`BlockDomain.GIVEN`), never seeded. For a wrapped
  block, what nothing states is the catalogue's value, as every door seeds it
  (`BlockDomain._setting`). `tests/test_review_stage6b.py` holds the scan
  (`seeded_defaults.scan`) to its lists: it reads the domain classes' source,
  and asks each wrapped block's domain what its block is handed by both
  doors; what it scans is what it covers, and a read through a path neither
  sees is not covered. A new mismatch fails until a person has read it, and one
  known and not yet mended is `KNOWN_DEFECTIVE`, asserted still so until it
  is taken off the list. Stage 6b's M1b mended fatigue, crack growth,
  corrosion, the flow networks, every schedule's stop, a drive's start and
  Norton creep's activation energy, which was declared in two units; its
  first review, the eight wrapped blocks and the controllers
  (`tests/test_seeded_defaults.py`, which runs every wrapped block by both
  doors); a test there holds that no parameter is declared on its method and
  in the table two ways.
- **A number a body cannot have is not published, and a goal on it is
  refused** (stage 6b, M1's second review, R2). `Domain.publishes` leaves out
  what a domain will not write in a body - a yield margin where nothing gives
  the body a yield strength - so no NaN is recorded beside the answer;
  `Domain.withheld` says why, and the compile refuses a goal that would read
  it, whether its own number, a reduction of it or a criterion read from it,
  in those words (`g4compile._check_goals_are_written`). A NaN never enters a
  goal, a reduction or a criterion.
- **A goal on a field reaches what can answer it, or asks** (stage 7, M1). A
  compile is three steps - the model step, the wiring step, `validate` - each
  one function the compile calls and the resolver asks
  (`g4compile.refusal`, `g4compile.wiring`). A goal's number of a field that
  nothing publishes as one is refused by object at the wiring step, the
  go-back sets aside the resolver's own choice only where what takes its
  place answers the field, and what is left is an open question of kind
  `field` (`Study._ask_fields`): it blocks, names what would answer and with
  what it needs, is kept by a save and is said when it goes. `validate` - what
  the machine lacks - is never gone back from.
- **A bridge says what a call fills.** An engine declares a port for every
  quantity it answers; a goal takes that port only where the bridge says a
  call fills it (`Adapter.profile_outputs`, `sends_profile`, `sends_mesh`), and
  an empty field after an engine has answered is refused by that engine's
  name.
- **A value answers only a question of a kind a value answers**
  (`Open.ANSWERED_BY_A_VALUE`: a state question and a choice; stage 7, N2 and
  K2). A field question is answered by a method that publishes the field;
  an answer written on it stays on it, is carried nowhere and said. Every
  reader that matches an answer by (quantity, where) asks the kind - the
  walk, the compiler's constants, a resolve's keepers, Vary's
  `open.<quantity>.<where>`, the sweep's `owner_of` - and a kind nobody has
  classed fails `test_field_goals` until someone does. (`g4autofill`'s own
  match by key is track L's, at its merge.)
- **A field question has one copy of its arithmetic** (`g4meshfield.over`,
  `extreme`, `numbers_only`), which `g4viz`, `g4reduce` and `Result` call;
  it reads the mesh's own places and measures, and nothing here interpolates,
  locates a point in a mesh or maps between meshes - that is preCICE's. A
  place is a node or a centroid, the first in mesh order with its ties
  counted; a share is a bracket; a field holding a NaN is refused before a
  question reads it.
- **A time beyond a criterion counts what was answered.** Crossings are
  linear between samples through `g4studytypes.crossing`; a goal's samples
  from before its producer first answers are left out (`Result.waiting`), and
  after its last answer are not counted (`answered_span`) - a per_step
  engine's last sample is held from its step's start, and said.
- **A transient per_step engine's sample at t is its state at t + dt**
  (stage 8, M3; review 37, AK1). A per_step answer is recorded at its
  step's start, and a transient engine - meshfem with `transient` -
  answers its state at the step's end. So its t = 0 sample is not the
  start, and its last two samples are equal, under coupling_time "end"
  too. The run says so in its messages, which a saved run keeps
  (`Adapter.answers_at_step_end`): read its times one step later.
  Recording at the step's end, or comparing by the calls' times, is
  stage 9's decision before its first run of record.
- **A ladder's h is the mesh made** (stage 7, M2's review, H1): from that
  engine's own meshes, h = (volume / cells)^(1/3); a knob whose run recorded
  no mesh has no size and says so. A ladder that is not asymptotic makes no
  correction, and the band on the study's own value adds its distance to the
  finest level tried.
- **A mesh on the wire travels in a file of its own** (`g4wire`, stage 7,
  M3): one VTKHDF file beside the JSON, named with its sha256; the JSON keeps
  the description. What is wrong is refused by name, never read around - the
  file missing, a digest missing or not the file's, a side without h5py, a
  description built without `g4wire.hydrate`. A connection whose wire can hold
  a mesh asks for h5py where its worker runs (`carries_mesh`). The file is
  written with h5py's defaults so HDF5 1.10 in WSL reads it; the solver tier's
  wire row reads it with VTK's own reader and with WSL's HDF5. A mesh whose
  points are not three coordinates each is refused on the wire by name (until
  stage 7b's M1b it was read back as other points).
- **A mesh's verdict is kept by its content, in one process** (`g4meshfield`,
  stage 7b, M1b): `g4wire` makes a key of everything `Mesh.problems` reads -
  not `name`, not `face_areas` - from the arrays it holds, sending and reading;
  a mesh already checked when it is sent keeps its verdict, and a mesh read
  and checked keeps its own, so the same content read again is not checked
  again. A hit is the check: the same words and the same measures object,
  within the process. The table is in memory only, bounded
  (`VERDICT_LIMIT`), behind one lock, and holds its meshes weakly - an entry
  never keeps measures alive (review 14, Gate's G2), and the latest mesh to
  hold them owns it (review 15, V1); a key read from a file is
  never taken, and a `g4wire.ReadMesh` changed item by item drops its key. A
  mesh built
  any other way - by the parent itself, or pickled across processes - is
  checked whole as before.
- **A goal is judged by one limit, and the others beside it are said**
  (`g4study.goal_limit`, stage 7b, M1c; Gate's C3): yours (`Goal.limit`)
  where it is stated, else the limit that follows the body's material, else
  the catalogue's criterion - and every module asks `goal_limit`, a share's
  level included; nothing else asks the catalogue for a goal's criterion but
  M0b's two makers of the material's limit. With yours stated, the account
  says which limit judged and which were shown, never one silently. A limit
  that is not one is refused by name at the compile. A saved run's goals are
  judged by the limits it recorded at save, never by one derived today.
  A run that recorded no limit for a bare share goal - a version-1 record, or
  a goal that is not one of the run's - still gives the share's number: the
  level that names its signal is the one the compile wires with no record
  (the catalogue's, as every run before M1c was wired), confirmed by the
  record holding that very signal, and where even that misses the record's
  one share of that quantity on that body is the answer, its level said as
  the run's own where a version-2 record holds it ("the run's own level, not
  your goal's" - the number is the share over that level; M1c's review 2,
  X1) - the level the run's goal of that share writes in its own reduction
  where it writes one ("fraction_above(1500 K)": 1500 K, whatever criterion
  judged it; M1d's review 1, AA2), else the level it was judged at - and as
  not recorded for a version-1 record (M1c's review 1, W1: a
  version-1 run's share read as a bare rule named a signal the record did
  not hold, and its number was lost).
  Nothing is judged by a level so found. Two things follow from one reader
  that are consequences, not defects: with your limit stated, a criterion on
  another quantity is shown and not judged, so its quantity is no longer
  asked for and stating a limit can change which methods the resolver adopts
  (no shipped goal has the shape; M1d's goals dialog will allow it); and
  `g4runfile.mesh_fields_of` matches a quantity in any dotted part of a
  recorded field's name where `comparable` reads the part before the body
  alone - no shipped name collides, and one rule for both would keep them
  alike (Reviewer's observations on M1c, review 16). And measured on the
  third: where the open study carries no model (`spec()` None), the reopen's
  comparison of limits then and now does not re-derive the material's limit,
  so a `material_limit` left on an open goal by an older compile reaches the
  sentence "the study open now would judge it by ..." and nothing else - the
  verdict and the page read the recorded limit (18 saved at 925 K, a planted
  stale 700 K: PASS against 925 K on the page, 700 K in the sentence alone;
  m1c/r1/obs2_probe.py). No window opens a saved run against a study yet
  (M1d's); when one does, that sentence should follow the model it has.
- **A timing claim says what its clock held, on a quiet machine** (stage 7,
  M3's review, K1). A ceiling is timed on the app's own path - the function
  the app calls, or the line it mirrors named - with what a solve makes made
  before the clock; a timing run lists the machine's processes at its start
  and end. A number timed on a path nobody runs decides nothing.

### How to verify

```
python tests/run_all.py                  88 regression groups, one at a time (67 took
                                         2 h 4 min on 3 October, beside other work)
python tests/run_all.py --jobs=8         the same, side by side (31 min on 4 October;
                                         stage 7; tests/compare_run_all.py compares two logs)
python scenarios/run_all.py              22 scenarios, 153 checks, ~10 min
python tests/run_engines.py              the 35 checks that drive real solvers
                                         or are too slow for the first tier, ~70 min
python tests/indicators.py               the two numbers at the bottom of the roadmap
python tests/reopen_sweep.py             what the app gives back of every study; --enforce judges,
                                         --selftest shows the sweep can fail (stage 5d)
python tests/run_engines.py --quick      the same, leaving out the long ones
python tests/run_all.py --engines        the first tier, then the second
```

There are two programs to verify, not one (track S). Their groups in
`run_all.py` - `front_door`, `two_programs` and the eight after it - build a
program's window and ask what it holds. A window is built withdrawn and only
`run()` shows it (track S's review 1, S2b), so no group of `run_all.py` puts a
window on the screen; `built_withdrawn` fails if one comes to. Until review 1,
two of them did. A change to either window is looked at by driving it: `python
multiphysics.py` opens Multiphysics, `python app.py` opens Radiation Tools.
`test_two_programs.py` is the one that fails if either program comes to import
the other's modules at start.

Neither runner takes an argument it does not know: `run_all.py` takes
`--jobs=N` and `--engines`, `run_engines.py` `--quick`, `--list` and check
names, and anything else is refused by name with nothing run. Until stage 7b's
M2 an unknown flag was ignored - `run_all.py --only example_studies` ran every
group, beside a hard line (11 October 2026). One group is run as `python
tests/test_<group>.py` from the repository's root.

`run_engines.py --list` shows what each check needs and which Python runs it.
The runner decides that a check cannot run here by asking the adapter's own
`available()` in that interpreter, so SKIP means the solver is absent and FAIL
means it is present and broken - never the other way round. Five of the checks
need no solver at all: `check_qualified_studies.py` over the 27 study files,
`check_qualified.py` against closed forms and `check_manufactured.py`, which are
too slow for the first tier, and the quick `check_cooled_component.py` and
`check_stateful_restart.py`.

To show that a change moved no number:

```
git archive HEAD -o base.tar
mkdir base && tar -xf base.tar -C base
python tests/study_snapshot.py take base before.json
python tests/study_snapshot.py take . after.json
python tests/study_snapshot.py compare before.json after.json
```

`compare` also names, as `NAN`, every signal or field of the second run that is
not a number in any sample, and never counts that study identical; the study
files group of `run_all.py` asks the same of every study it runs. Comparing two
solver-tier logs, count the rows you read against the runner's own `ENGINES:`
total: a comparison that read its tool column as one word skipped the five
"app numerics" checks through stage 6b until 21 September.

Only one of the 27 studies divides a body into cells, so a change to the spatial
domains is measured on their own cases too, the same way:

```
python tests/domain_snapshot.py take base dom_before.json
python tests/domain_snapshot.py take . dom_after.json
python tests/domain_snapshot.py compare dom_before.json dom_after.json
```

which says, case by case, whether the numbers are the same, the same to
rounding, or moved, and whether any step count changed.

A single test file run on its own needs both the repository and `tests/` on the
path. `run_all.py` sets that up; a direct run needs
`PYTHONPATH="C:\dev\Geant4app;C:\dev\Geant4app\tests"`, or its imports fail on
`test_thermomechanics` or `g4blocks`.

To see what the app can do, rather than whether it is broken, run one scenario
and read what it prints. `python scenarios/s17_pressure_vessel.py` is forty
years of a reactor vessel across eight domains, and it ends by naming the number
that decides the answer and does not come from the model. Every scenario is
built that way.

### The machine, as it was left

- **WSL `Ubuntu-24.04`**: OpenMC 0.16.0 in `/opt/conda/envs/omc`; nuclear data
  at `/opt/nucdata/hdf5/cross_sections.xml`, which has neutron data for **five
  nuclides only** - which is why a burned inventory is filtered through
  `g4native.transportable` before any transport sees it; the depletion chain at
  `/opt/nucdata/chain/chain_endfb80_pwr.xml`; OpenFOAM v2506 at
  `/usr/lib/openfoam`. Reach it from PowerShell, not Git Bash, which rewrites
  `/opt/...` into a Windows path.
- **preCICE 3.4.0** is the `precice` conda environment in the same
  distribution, `/opt/conda/envs/precice`, about 905 MB, named in
  `examples/engines/precice.json`; `g4precice.py` runs there.
  `wsl -d Ubuntu-24.04 -- /opt/conda/bin/conda env remove -y -n precice`
  removes it.
- **`.venv-engines/`** on Windows: the OpenMC Python API 0.16.0, Cantera 3.2.0,
  pycalphad 0.11.2, NumPy, SciPy and scikit-fem 12.0.2. Most solver checks run
  under it, and `run_engines.py` finds it by itself. Several compile studies
  with a heat stack in them, so it needs the app's own requirements too, which
  `requirements-engines.txt` now includes.
- **The base Python 3.13** has NumPy, SciPy, scikit-fem 12.0.2 and gmsh 4.15.2.
  Without scikit-fem a heat stack refuses to configure, by name. Without gmsh,
  23 volume-mesh tests and one backend test skip silently rather than fail, and
  the runner skips `check_meshed_heat.py` and `check_fem_calculix.py`.
- **CalculiX 2.23** is `tools/solvers/calculix/ccx_static.exe`.
- **Geant4 11.4** is installed twice, in `C:\Program Files\Geant4-11.4` and in
  `C:\Users\Casper\Geant4\install`. `g4build` finds the second, since no
  `Geant4_DIR` is set. It builds with CMake and MinGW g++ from PATH.
- A desktop and Start-menu shortcut still called **"Geant4 Project Builder"**
  runs `pythonw.exe Geant4Builder.pyw` from this folder. The app behind it is
  renamed; the shortcut and the launcher are not, because renaming something a
  person has pinned is theirs to decide. `create_shortcut.ps1` remakes it.
- **Codex may be running beside you.** Check for `codex.exe` before any bulk
  file operation, and look at what changed in the tree before committing.
- **h5py** (stage 7): 3.16.0 on HDF5 2.0.0 in the base Python and in
  `.venv-engines`; `python3-h5py` (3.10.0 on HDF5 1.10.10) in WSL's
  Ubuntu-24.04 system Python, for the OpenFOAM worker's wire, installed by
  Gate on Casper's word - `apt-get remove python3-h5py && apt-get autoremove`
  removes it.
- **`.venv-vtk/`** on Windows, git-ignored: VTK 9.7.1 and NumPy, nothing of the
  app's - the solver tier's independent reader of the wire's file, never
  `.venv-engines`. ENGINE_INTEGRATIONS ("Where the worker runs") gives the one
  command that makes it. **A clean export of a commit needs a junction to it**
  (`<export>\.venv-vtk` -> `C:\dev\Geant4app\.venv-vtk`), as to
  `.venv-engines`, or `G4_VTK_PYTHON` set, for the wire row to read with VTK;
  without it the row reads with WSL's HDF5 alone, and its line says so.

### Things learned that the code does not say on its own

- **Two routes to one answer disagree where there are two producers.** The
  coupled model took an engine's number from the first surrogate that answered
  and its shape from a table the last engine registered overwrote. With one
  engine per quantity, which is every test that existed, the two were the same
  engine; with two, one engine's watts went into the other's cells, 2.03 K off
  at a hot face. Put the number and the shape on one route, and test with two
  producers (stage 5b).
- **In a relaxed loop, an engine's own answer is not what the loop converged
  on.** The side channel's relaxation overwrote an engine's stored shape with
  the relaxed copy, so `field_for` after a run quietly reported the relaxed
  iterate. With the copy gone it reports the engine's last raw answer, one
  sweep's residual away - `check_coupled_transport` printed profiles 1 % apart
  on an identical computation. What a loop converged on is the value held on
  the port, and the record keeps it under the port's name (stage 5b).
  *(Superseded at stage 5c: the port held the relaxed copy while the model
  read the raw answer through the surrogate. An accepted loop now holds its
  last raw answers, so the engine's own answer, the port and the record are
  one value.)*
- **A saved study must reopen as the study that was saved.** Every re-resolve
  on the review page used to rebuild a study's engines from the catalogue, and
  14 of the 16 engine examples ran a different study once the app touched them;
  nothing said so, because each still compiled. Found only because study 28 had
  to run from the app. Keep what a file or a user chose, say which choices a
  method made, and refuse where two kept things write one value (stage 5c).
  Then ask the next two questions, which took three review rounds to reach:
  does the kept thing still compile, and does it outlive what brought it in?
  And before exempting a case from a refusal, find the reader that makes it
  safe - "two engines' heat is summed" was believed for a round, and nothing
  summed it. Stage 5d exists because the rule was never stated for the rest
  of a study.
- **A rule about state has to say where the state is.** Stage 5d's hold was
  "computed each time, never stored", and it was stored - in the questions the
  last resolve wrote. A method switched and switched back left a heat load
  adopted for good in 10 of 28 studies, and resolving twice could not see it,
  because the state that differed rode in the record being compared. Test an
  edit undone, not only a resolve repeated (stage 5d, second review).
- **Review the instrument before reading it.** The sweep that judges stage 5d
  went to review before the resolver it judges, and had four blind spots: an
  answered question counted as a question, notes read from a resolve the app
  never makes, a plan fingerprint without what blocks are built from, and
  "untouched" matched by mention. Mended, it found three defects the narrower
  one had passed. Its self-test breaks the resolver 29 ways and needs each
  named - and needs a resolver that keeps the rule to stay green, because an
  instrument that cannot go green steers the code wrong (stage 5d).
- **A corpus cannot show what it does not contain.** Every done-when clause
  read 44 of 44 while every study a user *makes* in the app lost its open
  questions after a save: no shipped file holds one. Reviewer found it by
  making each study again from its goals. When the rule is about files, test
  a file the app itself writes, not only the ones in the repository
  (stage 5d, fourth review).
- **The catalogue cannot tell an orphan from a contributor.** Listing stated
  domains "nothing asks of" named convection, radiative exchange and a wake
  field in 20 of 44 shipped files: a domain that adds into the shared state is
  read by nobody. What releases a stated domain is the user acting on it
  (stage 5d).
- **Before trusting "the same", check the comparison can see a difference.**
  The first probe of what a re-resolve gives back compared a plan's
  connections. 21 of the 28 studies have none, so it read 39 of 44 files as
  unchanged where, by the physics that would run, 26 of the 27 older studies
  had changed (stage 5c).
- **A setting is tested at a value where it matters.** `coupling_relax` reached
  no partner of an engine asked before the clock, and every run that used one
  sat at relax 1, where that is invisible: 0.5 and 1.0 gave the same transport
  answers digit for digit. Fixing it exposed the next one, a first answer
  blended into a zero nobody computed (stage 5c).
- **A loop with a Monte Carlo member converges to a floor, not a point.** After
  one feedback every norm sits at the tallies' scatter and halves with four
  times the histories. Set the tolerance against the measured floor, converge
  an amount on the fraction that moved rather than its emptiest bin, and put a
  second seed's spread beside the answer (stage 5c).
- **Count the routes before removing one.** Tracing which side-channel route
  each suite actually took showed the surrogate path used by one test, the
  lookup by three test files' hand-built systems, and nothing by any scenario
  or shipped study - which said where a number could move and where to look
  when one did (stage 5b).
- **One run is not an attribution.** Stage 5b put a 0.05 % movement in
  `check_coupled_burn` down to its new rule because one run with the rule
  moved and one with it switched off matched the old code. The check
  scatters by that much between runs of the same code, before the stage as
  well as after, and it never reaches the rule. Repeat a check before
  crediting a difference to a change, and trace that the change is on its
  path (second review of stage 5, found while re-running the solver tier).

- **Two backends behind one bridge keep one contract, or the choice between
  them changes the answer.** meshfem's CalculiX path and its in-process path
  solved the same mesh to seven figures, and still disagreed about a face that
  meets another at a different temperature: one refused it, the other let
  whichever face's name sorted last win. Agreement on every case that was
  tested said nothing about the case nobody had put to both. Put the rule in
  the bridge, before either backend runs (second review of stage 5, F1).
- **A solver answers a question with no answer.** A steady solve on a body
  with nothing fixing its level returned -6e15 K rather than failing, and a
  matrix singular only to rounding does the same. Check the structure before
  solving and the residual after, and say which faces are missing (second
  review of stage 5, F2).
- **A boundary is where a finite-element backend is easiest to get wrong.**
  Two of the three defects found in `g4fem` were at one: a face that reported
  only the heat reaching a free state, which read zero on a body one element
  thick, and two faces holding one node at whichever value was named last,
  which moved an interior vertex by 21 K when the faces were listed the other
  way round. Neither shows in a net balance or in a refined mesh - the first
  needs a coarse one, the second needs faces that touch. Test the boundary
  where elements span the body and where faces meet (stage 5 review).
- **Three copies of one operator disagree where nobody looks.** A current
  through a tube's wall took each shell's height at that shell's own outer
  radius, which put a tube's resistance 28 % low, and no test had asked; matter
  crossing a curved body took each face's area over the distance between cell
  centres, a second-order approximation beside the heat's exact shells, 0.20 %
  off on an eight-cell wall. Collapsing the three onto one assembly found both,
  because one of each pair had to be chosen (stage 5).
- **A number that ends near nothing differs by all of itself.** Compared by its
  final value, a mixed body's spread read 16 % moved and a steady flux 5 %;
  both were rounding on numbers that had decayed to noise. `domain_snapshot.py`
  scales each difference by the largest the signal ever was in the run.
- **Stretched tetrahedra converge slowly.** Refining a quarter tube radially and
  around while holding its axial count made the largest error fall by 1.8 per
  halving; refining every direction, by 2.8, and the RMS by 3.9. A solution that
  does not vary along the axis still needs elements that are not needles.
- **scikit-fem 12.0.2's local matrices are (elements, nodes, nodes)**, and
  `MeshLine1(array)` leaves a flat array flat, which fails deep inside a basis
  with "not implemented for the given dimension" - build a line with
  `MeshLine1.init_tensor`.
- **CalculiX prints seven figures.** Two finite-element codes solving one
  linear system agree to half a unit in the seventh figure of what CalculiX
  writes - 5e-5 K at 700 K - and a check that asks for more is asking about the
  print format.
- **A name made safe is a name made ambiguous.** Stripping punctuation from a
  body's name to build a block's name turned `Body-A` and `Body_A` into one
  name, and wherever the code reused a block because its name already existed,
  one body silently got the other's number - a stage 4 reduction, and a stated
  constant from long before it. A readable name is a label; what decides two
  things are one has to be their identity as written (stage 4 review, F1).
- **A solver's mesh has a time too.** OpenFOAM writes a moved mesh's points,
  and a changed topology's faces, into time directories, and a field belongs to
  the mesh of its own time. Reading `constant/polyMesh` beside a final-time
  field put it where the mesh had been (stage 4 review, F2).
- **A solver's nodal field is not what it computed.** CalculiX computes
  stresses at integration points and writes them to the `.dat` exact to seven
  figures; the nodal stresses in its `.frd` are extrapolated and averaged, have
  six figures, read a uniform stress 4e-5 low on a linear brick, and on the
  pressurised tube read the bore 4.7 % low - every tetrahedron around a bore
  node lies further out, where the stress is lower. The largest node still came
  out 1.7 % high. Know which field a number was taken from.
- **Summing Monte Carlo bins in quadrature was neither the answer nor a
  bound.** One history scores in several bins, and a statepoint keeps no
  covariance between them. On the axial pin the quadrature sum said 0.0783 W
  where the tally over the whole pin said 0.0722 W. Only a tally over the whole
  is exact; the bins' deviations summed are a bound.
- **A point on a boundary is in no cell.** OpenMC's half-space test puts a
  point exactly on a surface outside the cell it bounds, and a quarter of a
  meshed pin's nodes sit on its surface. Place a mesh cell by its centre.
- **A block that remembers its last answer holds history, even when the answer
  is a pure function of what came in.** The first `Reduction` block kept its
  last number on itself to spare a recomputation, and the source audit in
  `test_review_stage5` - every private attribute written during a run - found
  it before anything else did. The cache moved to `g4reduce`, keyed on the
  field's digest, and the block carries nothing.
- **A zeroGradient patch writes no value.** OpenFOAM writes `value` for a
  calculated or fixed patch and nothing for zeroGradient, whose faces hold their
  cells' values by definition. A cyclic patch writes one in a flux field and
  not in a cell field.
- **A loop that converges on Monte Carlo noise does not converge.** A study
  looping OpenMC at cut-down settings with meshfem moved its heat profile 6 %
  per sweep on noise alone against a 2 % tolerance - invariant 29, met again
  while writing a check.
- **An identity that leaves something out is a cache of the wrong answer.** A
  mesh's fingerprint without its stated measures, and a mapping cache keyed on
  an object with a public list inside it, both passed every test written with
  them, because each test built a fresh value and never changed one. A review
  changed one. Anything that decides two things are the same has to cover
  everything the answer depends on.
- **Conservative mapping is exact and lumpy.** Between two meshes about as fine
  as each other it keeps the sum to rounding and puts 26 % to 65 % RMS error on
  the density at a node, and carried into CalculiX it more than doubled a
  pin's peak temperature rise. Carry an amount that feeds a field solve
  `scaled-consistent`, and read its `scale` rather than its residual, which the
  scaling makes exact.
- **CalculiX's reaction at a held node leaves out the load placed on that
  node**, so a balance built from `RFL` alone read half the heat missing. And
  CalculiX reads a number from at most twenty characters: a load written to
  seventeen figures with an exponent stopped the first real run.
- **preCICE couples processes.** Two participants in one Python process hang;
  its default partition-of-unity clusters failed at 13,616 vertices; and
  unless profiling is off it writes `precice-profiling/` into whatever
  directory it was started from. None of that is in an error message.
- **A contract that is declared is not yet enforced.** Stage 2 checked that two
  ports agreed about a direction and never that the field between them ran
  that way; checked that a required wire existed and not that anything came
  down it; and compared a field's numbers between iterations without its
  measures, direction or body. Every test written alongside the contract
  passed, because each sent a value that honoured it. An outside review found
  all four in one sitting by sending values that did not. Write that test.
- **A small band is not a resolved mesh.** Twenty-six shipped studies divide no
  body into cells, so the only thing a convergence study can refine in them is
  the time step. Its band came back as small as 1e-11 % - true - and was printed
  in the same column as the plate's 0.03 % mesh band as though it said the same
  thing.
  Anything that reports how good an answer is has to say what was refined.
- **A check that nothing runs is already broken.** The 20 `check_*.py` files were
  the only ones that drove real solvers, and no runner ran them; stage 1's one
  regression surfaced because somebody ran one by hand. `test_engine_runner.py`
  now fails if a check file is added without being listed.
- **A group with several slots is not a body with several cells.** Ask the owner
  whether it has `cell_axis` and `cell_measures`. Anything that turns "width
  greater than one" into a profile makes a shape that describes nothing.
- **A solver worker imports the core under someone else's Python.** OpenFOAM's
  runs under Ubuntu's `python3`, which has no NumPy. Stage 1 broke
  `check_coupled_openfoam.py` in two seconds by importing NumPy at the top of
  `g4blocks`. `AWorkerNeedsNoNumPy` in `test_sparse_jacobian.py` blocks both
  packages and imports the worker, and anything new at module level in those
  three files has to pass it. OpenMC's worker did not notice only because its
  conda Python happens to have NumPy.
- **OpenBLAS threads make mid-sized dense factorisations slow on this machine.**
  A 320-by-320 `lu_factor` took 140 ms against 1.3 ms on one thread - 32 cores,
  oversubscribed. `System.DENSE_LIMIT` keeps LAPACK to 64 states and hands
  anything larger to SuperLU.
- **Timings move with how hot the machine is.** One benchmark read 18.8 s cold
  and 35.4 s after six minutes of load, and a stage 2 run that looked twice as
  slow was 1.7 % slower side by side. Compare back to back, never across
  sessions.
- OpenMC 0.16 reads a single-file `model.xml` *in preference to* the separate
  XML files its depletion operator writes for itself. Anything the app writes
  as `model.xml` has to be a valid transport input already.
- A distribution of an *amount* (watts, moles) is `total` and sums; of a
  *value* (temperature, W/m3) is `local` and averages. Shaping `heat_source` as
  local once took a body to 10578 K instead of 460.
- For a uniform source the finite-volume stack puts each cell *exactly* on the
  continuum solution, so a constant-source case cannot measure an order. Use a
  varying one - a manufactured solution, or a real profile.
- An engine's held response is first order in the macro step, whatever the
  integrator underneath does; `check_manufactured.py` measures it.
- `temperature_max` converges at first order even on a second-order scheme,
  because it reads a cell centre half a cell from the face.
- Compare a solver against its *own* counts, not against arithmetic. A starting
  count 0.051% off the solver's turned a clean burn into a 9% spread.
- Moving this repository out of OneDrive left CMake caches holding the old
  absolute path; `g4field` now discards a cache configured somewhere else.
- Edit files that contain backslashes or `\n` escapes with a script file, never
  through a shell heredoc - the escapes are consumed twice. See *Traps*.

---

## What it is

A desktop app (Tkinter, with NumPy and SciPy under the integrators) for
describing a physical system and evolving it: a general multi-domain simulator
of 50 capabilities over 82 methods and 15 study types, in which particle
transport is one domain and Geant4 one engine.

It is **two programs** since track S, sharing one window shell (`g4shell.py`),
one set of shape and material dialogs (`g4dialogs.py`) and the theme.

**Multiphysics** (`multiphysics.py`, launched by `Multiphysics.pyw`) is the
system simulator: fill a geometry with molecules and evolve transport,
chemistry, heat, flow, mechanics, diffusion, damage and neutronics on one clock,
in-process or through the six native solver bridges. It is a guided sequence,
one question per screen. Geant4 is one of its engines, reached through
g4engine, g4field and g4live, not through the other program.

**Radiation Tools** (`app.py`, launched by `Geant4Builder.pyw`, the name
existing shortcuts point at) holds the two workspaces the simulator grew out
of, kept because they still do their job, both page-and-rail and both on its
header. **Geant4 project** configures a Geant4 simulation and generates, builds
and runs its C++. **NAA simulation** does activation physics and synthetic HPGe
spectra.

The two programs share no file. Each window keeps its own geometry, and a study
file carries the Geant4 settings the simulator runs with.
`tests/test_two_programs.py` holds that neither imports the other at module
level.

Do not let that origin bound the design. The scope is the whole engineering-simulation
space, including the non-physics half - control, reliability, economics,
compliance - and "what kind of question is this" is its own axis, most of whose
answers are not a forward run.

About 55 500 lines across 45 modules, plus 4 100 lines of worked scenarios and
21 400 of tests and checks.

Two folders are the app's own worked examples rather than its machinery.
`scenarios/` holds twenty-two complete systems driven from Python, each with its
own opinion of whether its answer is believable. `studies/` holds 27 files the
app opens directly: twenty forward runs of those systems, and seven asking the
other kinds of question. Between them they are the best documentation of what
the thing can do, and the place a defect in new physics surfaces first.

---

## The layers, outside in

| | |
|---|---|
| `multiphysics.py` | The Multiphysics window: the System flow and its geometry panel, nothing of the Geant4 or NAA pages. Its status bar counts "Geant4 custom material(s)" (`CUSTOM_MATERIALS_WORD`, stage 7b M5b), never to be read as the person's catalog |
| `g4shell.py` | The window shell both programs subclass: header, rail, page host, status bar, logs, the module-version check, `run()`. The status bar's count of Geant4 custom materials takes its word from `Shell.CUSTOM_MATERIALS_WORD` per program |
| `g4dialogs.py` | The isotope, element, material, volume and layer dialogs both programs edit bodies with |
| `launcher.py` | What both double-click launchers do: no console, errors in a dialog and in error_log.txt |
| `g4interview.py` | The System flow: one question per screen, the results view. `MethodDialog` picks a method **and sets its constants** through `ParamEditor`. Since stage 7b's M1d, the doors to `g4runfile`: the run window's "Save this run" (into the runs folder) and "Save this run in..." (a folder the person picks), a stopped run offered too; the run step's "Open a saved run..." (`SavedRunDialog`: the run as it ran, its goals judged by the limits it recorded, "Compare with another saved run" on one mesh); `GoalDialog`'s "Your limit" (`Goal.limit`), with `goal_limit`'s account of what judges and what is shown beside |
| `g4llmui.py` | "Describe it in words": the paragraph, the proposal, and the button that applies it. Nothing is changed until that button |
| `g4autofill.py` | Prose → a `Draft`, through focused goal, condition, method, parameter, and audit stages, **every field checked against the catalog and source text**. Answers the interview and only the interview: it reads `SystemSpec` for body names and **never writes to it**. `Draft.repairs` is what was corrected or dropped, and it is shown, not swallowed. `apply()` is the only thing here that mutates anything, and it mutates only the `Study` |
| `g4llm.py` | The pipe to a local model (Ollama / OpenAI-shaped). Stdlib only. Knows no physics; its contract stops at "well-formed JSON came back" |
| `g4spatialpage.py` | Molecules and Geometry panels, and their dialogs, including `ReactionDialog` — the reaction set, transients, G values and diffusivities. Since piece 2: `BodyPanel` (a body edited beside the 3-D view, what fills it and its properties' words), `LayersDialog`, `MoleculeDialog`'s read-back of a formula and its isotopes, and the outside row (`read_outside`, `write_outside`, the ideal-gas density and its range). **The materials panel (stage 7b, M5b, Frontend's):** a part is named first; FILLED WITH takes a material from the person's catalog (MY MATERIALS), the library, or one defined by the person ("Keep it in my catalog" ticked by default), drawn by `g4materialui`; what the catalog holds otherwise is said, never applied, with "Take the catalog's version" (the version the body showed, or said changed since) and "Remove from my catalog" (the read the list showed, a conflict said). The window changes a body's matter and the study's table only through the backend's doors - `set_matter`, `name_material`, `put_material`, and Undo through `restore_matter` - and writes none of their fields (a source test holds it). At the window's own size what is asked for is brought into view; the body list reads "<material> · <parts>", and "<material> - differs from your catalog · <parts>" for a body whose copy differs - drawn at a list refresh (open, edit, Undo), so a catalog changed by another window is marked at the next refresh (a known edge, Gate's ruling 16; the panel says it on select) |
| `g4catalog.py` | **What can be asked**, as data: quantities, capabilities, methods, engines, loads, criteria, study types. `mass_flow` is a load since M0b (stage 7b), read by a coolant method's `m_dot`; a load id it does not hold is refused at compile |
| `g4study.py` | A study, and the resolver that turns goals into a model. `goal_limit(goal, result=None)` is the one reader of the limit a goal is judged by (stage 7b, M1c): `Goal.limit` (yours, `{"sense": "not_above" | "not_below", "value": x}` in the quantity's catalogue unit) judges where it is stated, else the limit that follows the body's material, else the catalogue's criterion; the others are shown beside it, not judged, and said; for a saved run, the limit it recorded |
| `g4compile.py` | A study → a runnable `g4system` graph, couplings wired. A criterion that stands in for a material's property says so (`stand_in_limit_notes`); `melt_generic` follows a body's measured melting point (`follow_material_limits` sets `goal.material_limit`, never saved; stage 7b, M0b) |
| `g4studytypes.py` | The 15 kinds of question, each as a tree of runs. Each `Run` keeps the plan it ran (`Run.plan`: its own copy of the study, its assignments applied - compiled in `Runner.trial`, or, for a trial run in another process, compiled here from the study it ran when first asked for), and its result finds it (`run_of`) - so a run saved from a study of several runs is recorded as the run it was (stage 7b, M1d's review 1, AA1) |
| `g4materials.py` | The person's own materials catalog (stage 7b, M5a): `catalog.json` in "Geant4app materials" in the home folder, or the file `GEANT4APP_CATALOG` names, said as that choice (`catalog_path`, `catalog_said`); schema `geant4app.materials` version 1, `{"schema", "version", "entries": {name: entry}}`; an entry is a material as made - `name`, `mixture` (as `Mixture.to_dict` writes it), `molecules` (the person's own it uses), `colour`, `made`, `changed`, `digest`. **The digest rule:** sha256 (64 hex) of the UTF-8 bytes of `json.dumps({"name", "mixture", "molecules"}, sort_keys=True, separators=(",", ":"), ensure_ascii=False)`; colour, made and changed are outside it, and two copies differ exactly when their digests do. A catalog or entry of another shape, or an entry whose digest is not its definition's, is refused by name (`CatalogError`) - so is text that is not UTF-8 or nesting deeper than a catalog is read, never a bare error (review 25, AD3). Written whole: re-read before every write, written to a temporary file of the writer's own beside it and put in place (`os.replace`); an entry changed on disk since it was read is said with both digests and not overwritten (`CatalogConflict`). One writer at a time (review 25, AD1): each holds the operating system's lock on `catalog.json.lock` across its re-read, check and replace, writing its line there ("process N since T"); a writer that dies lets go with it; one still held after `LOCK_WAIT` (10 s), a replace a reader holds off past `REPLACE_WAIT` (2 s), are said by name, nothing written; reading takes no lock. `rename` refuses a new name `keep` refuses (AD2). `said_on_load(model)`: a material the catalog lacks, or holds otherwise (both ways, `differences`), is said and never applied; no catalog file is said once; a model naming none reads none. `tier_group(word)`: MEASURED / ESTIMATE / YOURS / NOT KNOWN, the tier's own word always beside |
| `g4materialui.py` | What a material looks like in Multiphysics' window (stage 7b, M5b, Frontend's; Casper's design of 12 October): its swatch and phase, a composition bar by mass, a periodic table lit for its elements, and a card of its numbers each with where it comes from. Drawn, never written: every number is `g4props`' (the reader the engines use) and every tier word the backend's, the value's own tier beside it. Its colours come from `theme.py` (`TIER_BADGES`, `MATERIAL_SWATCHES`, `ELEMENT_COLOURS`, M5b's additions), and no colour carries a meaning alone - each element is named in text beside its colour |
| `g4runfile.py` | A run written to disk and read back as the run it was (stage 7b, M1a): `run.json` (schema `geant4app.saved_run` v4 - a v1 record is read, its goals said as not judged; v1 and v2 read with no coupled windows, as no engine ran such a solve before v3; v1 to v3 read with no `within` - the app's commit, the study as it ran - its system written measured - and its digest, every `Result` attribute but `restart`, each field's samples, what the run ran on, the plan's account verbatim, the limit each goal was judged by, as `goal_limit` returned it at save, and - since M2 - a coupled solve's own windows by engine, `Result.windows`; since M1d's review 1, `within`: where a run of a study of several runs sat - its label, what was set and to what, and the digest of the study it was varied from - null for a single run) and `fields.vtkhdf` through g4wire. A saved run is the run as it ran, within its study: the study recorded is the run's own copy (`Run.plan`), never the study it was varied from, and reopened beside the open study, what differs is said by key and value, with where the run sat - said, never applied. `load` gives a `SavedRun`, which is a `Result`, bit for bit; what is wrong is refused by name - every number it reads (what a run of several was set to, the result's times, wall time, steps and series, a recorded limit) held to a window number's rule, an int or a float a float holds, finite, a series keeping the NaN a run wrote by name (review 24, AC1/AC2). A saved run cannot be resumed; its goals are judged by the limits it recorded, and a limit the open study would judge by otherwise is said beside. `compare(first, second, quantity, body, when)` gives the second run's field minus the first's on the one mesh both are on - the finals or a time both recorded; two meshes refused (stage 9's mapping). On reopen beside a study, a differing digest is said with where the two differ, both ways. Written to a chosen folder (never over anything), or a new folder in the runs folder - by default "Geant4app runs" in the home folder, outside the repository; the one `GEANT4APP_RUNS` names is said as that choice, and as inside the repository where it is; a name already taken gets a number |
| `g4qualify.py` | What an answer is worth: refinement ladders, observed order, Richardson extrapolation, the GCI band, the four error sources kept apart, and whether anything in space was refined |
| `g4domain.py` | Domains sharing one state vector; `CoupledModel`. Each method's `READS` table says what it reads of a body's material and what it does where the material has none - its own default (said at compile), `REQUIRED` (refused at compile, by name, by `Domain.check_reads`, after every method's own `check`), `REQUIRED_FROM_M0B` (a zero is no default: refused at compile as `REQUIRED` is, since M0b), `OPTIONAL` (withheld in its own words), `BODY`, `SETTING` - and it reads through `Domain.material`/`material_known`/`material_found`, so table and code cannot disagree (stage 7b, M0c). **`Domain.initial` is never called**: there is no run's start to hang a check on, so a backstop lives in `check()` (thermal stress's `_constants_known`, after `check_reads`) or at the read itself (contact's modulus) |
| `g4engine.py` | External codes: adapters, usage modes, surrogates, JSON protocol. Each adapter declares what it reads of a body (`BODY_READS`, each conditional read with its condition), where its connection names further reads (`NAMED_READS`, resolved by `named_body_reads` - a deck's tokens, a held face's input, a depletion's `power_from`, a formula), what its connection states in the body's place (`STATES`) and what it checks unchanged between calls (stage 7b, M1a); `tests/test_engine_reads.py` reads the workers' code against them and records Geant4's reads, and the tier's last check replays real requests through the real solve |
| `g4native.py` | The six bridges that drive a solver directly — Cantera, OpenMC, CalculiX, OpenFOAM, pycalphad, and `meshfem`, which meshes the app's own geometry instead of being handed a case — and the worker they run in. **One class and one `@solver` function per engine**; everything the shared code needs is declared on the class, and the class joins the registry by existing |
| `g4props.py` | Where constants come from, and how well each is known. A name that is no property is refused (`PropertyError`), never 0; n/a is neither known nor trustworthy; a value a person states (`Mixture.state`) is tier `stated`, beating every other source; `tier_word` gives the one word a window shows - MEASURED, ESTIMATE, YOURS, NOT KNOWN (stage 7b, M0c). Each property states the range any material has (`RANGES`: above 0, Poisson between -1 and 0.5, emissivity between 0 and 1, expansion of either sign); a value outside is refused by name - by `Mixture.state`, and at compile for a file's or a method's - in the words the window shows (`range_refusal`; Reviewer's H2 on piece 2's merge) |
| `g4molecule.py` | Molecules, isotopes, mixtures, ready-made materials. A formula's full stop is a decimal point, except `.nH2O` ending it (n waters); a full stop before any other adduct is a decimal point too, so `C4H10N2.2HCl` reads N 2.2 - write `*` for an adduct. A stored formula goes through `read_stored`, which says at load when it reads differently from the reader before stage 7b. A saved region keeps its ready-made material's name and measured values (stage 7b, M0a): a stored name is checked against the parts and density at load, the library's current values speak for it and a differing stored value is said; `picked_mixture` is the window's hand-over: since piece 2's merge the body panel fills a body through it, so a material picked in the window keeps its name and measured values, and an edit to its parts or density says its properties became estimates. **The shipped studies and examples carry their materials' names since M0b's re-make** (9 October 2026): their makers save measured; a file written before then, keeping no name, says per region which measured value it runs without. Each ready-made material states its phase (`PHASES`: liquid sodium and FLiBe are liquids), and a mixture carries it by a phase stated for it (`state_phase`, written as `"phase"`; stage 7b, M0b), else by its label (M0c), else reads as its largest part: 01's Jacket (sodium) and 02's Breeder (FLiBe) read liquid by their labels, 01's Core (a LiF/BeF2/UO2 salt no ready-made material matches) by its stated phase, and a liquid's dpa is withheld and said (`DamageNRT.displaces`; a gas release made per displacement is refused there). The body panel picks a material through `picked_mixture`, which keeps the label; an edit to the parts drops it, and the mixture then reads as its largest part too. Reading the phase by `recipe_matching` was not needed: the re-made files carry their labels (review 6, F1) |
| `g4motion.py` | Bodies that move, as formulas in time or in model state |
| `g4regions.py` | Volumes as regions; `SystemSpec`; `config_at(t)`. A placed child displaces its mother's material, as Geant4 has it (stage 7b, the cut): a region's volume, mass, heat capacity and moles are its shape less its children's space (`Region.cut`, set by `sync_regions`); a child in a hollow mother's bore takes none; a box sticking out of a box is cut by its exact part inside and said, and a Geant4 engine refuses it; any other crossing, two overlapping children, a turned child or a part/mesh inside another are refused by name; meshfem refuses a mother whose children it would not cut. **The World is no region** (Frontend's C7, stage 7b): its material is read only by Geant4; heat methods read their own ambient settings; the `ambient_pressure` load is read by nothing; every shipped World is G4_AIR, while 19 radiates to 4 K and 18 to 250 K - no effect, as none of them runs Geant4. **A study's one materials table** (stage 7b, M5a): `model.materials = {name: entry}` (entries as g4materials writes them), and a body's `"mixture": {"material": name}` - its matter IS that entry's, resolved at load so every method and engine reads what it read before; `Region.material_name` keeps the name, and a save writes the name, never a mixture beside it (an edit made beside the name is refused: a named material is defined once, for every body naming it). A body's matter changes through three doors, never through the fields (review 25, AD4; Gate's ruling 8): `Region.set_matter(mixture)` gives a body a mixture of its own (None = emptied), clearing the name or a name refused on reading - the body panel's fill and Empty and the drafter's edit of contents come through it; `SystemSpec.name_material(region, name)` makes a body's matter the table's material, resolved by the one resolver loading uses (`_named_material`), a name the table lacks refused, the body unchanged; `SystemSpec.put_material(name, entry)` checks the entry as the catalog's `keep` does, then keeps it and resolves again every body naming it (or refused for want of it). Matter put beside a name by any other path is refused at save, naming the door. A body's refusal lives on the body and a door clears it (`material_refusals` is the table's then the bodies'); an entry put here is written only while some body names it, one the file held as read. A repeat put on a body leaves each instance naming the material its description named, or carrying its refusal said in the instance's own words (`_name_as_described`, M5a review 2's AE1), and a saved repeat writes the name once, on the description. Undo puts the bodies and the table back through `SystemSpec.restore_matter(regions, materials)` (Gate's rulings 10 and 14), which derives the table's refusals again from what the file held (`_table_refused_again`, reading's own derivation) and resolves every body's name again by the one resolver: a name cured by the restored table is named, a name whose entry it lost is refused by name. A body holding both a name and a mixture of its own, a name the table lacks, and a table entry not of an entry's shape are refused by name at compile, and written back as the file held them. Neither key is written by a study naming no material |
| `g4system.py` | The core: blocks, typed ports and the ranks that move their values, the exchange loop, restart records, and the rk4/rk45/ros2 integrators on NumPy arrays with a structured sparse Jacobian. Predates all the above |

Physics lives in six modules beside `g4domain`, which keeps the shared
machinery and the nuclear domains. They join the registry through
`g4domain.adopt`, which works whichever module is imported first:

| | |
|---|---|
| `g4mech.py` | thermal stress, creep, fatigue, crack growth |
| `g4matter.py` | corrosion, combustion, melting, transformation, grain growth, gas release, ablation |
| `g4flow.py` | flow networks, boiling margin, dispersion, wakes |
| `g4fmu.py` | **A network model from another tool** (stage 7b, M3): `flow_network.fmu`, an FMI 2.0 Model Exchange FMU whose continuous states the model holds - `FMUNetwork` claims them as state slots, adds the FMU's derivatives at every evaluation, reads `heat_source` on its body as the FMU's heat input, publishes its flow as the body's `mass_flow` and its own energy terms (heat in, out, held, boundary) on the body's `energy_balance` against `energy_in` integrated alongside; rollback is the app's own checkpoint of the state. The FMU is held in this process where the Python has FMPy (`InProcess`), else by a persistent worker under .venv-engines (`Worker`, g4precice's JSON-lines family, refused by name past its timeout or when it stops) - held equal at 1e-10 by `check_natural_loop`. `claim` opens the FMU only for its admission and lets go at once (a compile holds no process); the run's worker opens at its first evaluation and closes at `finish` (`CoupledModel.finish` passes the end of a run to every domain). `admit`: the connection's names exist with their quantities' units, an output aliasing a state reads as that state, and the purity detour (the derivative at the same (t, x) after a 5 s, 1e-3 detour, within 1e-10 of the largest) |
| `g4fmu_worker.py` | The FMU's side: `Core` (FMPy) - validation, refusals by name (not FMI 2.0 Model Exchange; co-simulation without get/set FMU state; an FMU with events - event indicators, discrete variables or a time event scheduled at initialisation - whatever it declares of its FMU state: the block handles no events, and event handling is a build of its own with its own sealed check, not in 7b (review 29)), `evaluate` (outputs read BEFORE the derivatives: an OpenModelica export left a state-aliasing output stale after getDerivatives), `purity`; and `serve`, the worker run under .venv-engines. Imports nothing of the app |
| `g4openmc_app.py` | **An OpenMC model built from the app's own bodies** (stage 8, M1b): `build_model` makes each body of the geometry by CSG - a box by six planes, a tube by its cylinders and two planes, a sphere by its spheres - at the place the app puts it (`g4placement.absolute_centre`), each body's cell cut by every body below it and the vacuum-bounded void box by every body, so a child in a hollow mother's bore is one cell's alone (stage 8, M2-0: review 33's AI1); the connection's materials by `material_id` (its nuclides, or elements expanded at natural abundance by OpenMC), its tallies by id on each body's cell, a point source at the first transported body's centre. Refused by name: a turned body, a part or a mesh, a child sticking out of its mother's outer surface (`within`, exact for every pair of the three shapes; review 33's AI2), a body with no material, two bodies on one cell, and a nuclide the library lacks (`lacking`, before anything runs). Chosen by a connection's `"geometry": "app"`, which names no model file and is no reference case (`OpenMCAdapter.required_keys`, `is_reference_case`); the placed-body refusal is lifted only for it. Godiva built so is the hand model's k to every digit. Stage 8, M2 (KRUSTY) adds, each failing first: the connection's `temperature_method`, with a temperature the library cannot serve refused; an element's nuclides and atom fractions recorded beside the built model; beta_eff and the generation time by OpenMC's IFP (`StatePoint.get_kinetics_parameters`) when the connection asks; a solid tube cut out of a tube (`g4placement.tube_cut_volume`; Geant4 refuses a cut); `thermal_scattering` per body into `add_s_alpha_beta`, checked against the library and the body's nuclides; a `{void: true}` body, its own cell with no fill; and bodies in one mother that overlap refused by name |
| `g4follow.py` | **A body's dimensions following its displacement** (stage 8, M1c): `follow(volume, displacement_vector)` moves a box's half-lengths by its face pairs' mean displacement, a tube's half_z the same way and its radii, and a sphere's radii, by the radial change fitted together with the rigid translation over the named curved face (least squares; the body's mean displacement is not its centre's translation where a mesh's nodes crowd - 1.8e-3 short on a gmsh sphere). The centre is not followed in M1 (a free body's translation is its holding's choice). Exact for a uniform dilatation; the record gives each face's nodes, extremes and fit residual. `volume_of` is `g4regions.shape_volume`'s formulas, so the caller keeps the mass: density = mass / followed volume. `small_strain` (stage 8, M2-7) is the largest |u - u_rigid| over the smallest edge, with the rigid part fitted by least squares; it is recorded, not judged (S4 judged the largest strain-tensor component) |
| `g4elec.py` | joule heating, battery ageing, reliability |
| `g4life.py` | dose response, excitable tissue, population growth |
| `g4nuc.py` | decay heat, dose at a distance, sources with a shape in time |

Flow of a study: **catalog → resolver → study file → compiler → graph → run**.

---

## Invariants — break these and things go quietly wrong

1. **Domains share one state vector.** Chemistry, heat, damage and kinetics are
   integrated together, not wired as signals. Radical recombination in
   nanoseconds beside composition over hours is what stiffness means; an
   explicit hand-off between them would sit in the worst possible place.
   `tests/test_equiv.py` proves the decomposition still reproduces the old
   monolith bit for bit — if that fails, a domain's physics changed.

2. **Owning and contributing are different.** `SpeciesInventory` owns `moles`;
   chemistry, radiolysis and diffusion *contribute*. Turning reactions off in a
   body must not make the body stop existing.

3. **Sources are published in a pass before derivatives.** Fission power must
   reach the heat balance in the *same* substep. A one-step lag would be
   invisible and would cap the resolution of every internal coupling.

4. **Engines never join the state vector.** A Monte Carlo run has no derivative.
   Two mechanisms bridge the gap: a **surrogate** (linear response, re-fitted
   each call) and **coefficients** (the engine reports `alpha_fuel`, `beta`,
   `Lambda`; `PointKinetics` integrates them at solver resolution). Both are in
   `g4engine.py` / `g4domain.py`.

5. **`Method.ready()` is asked, never declared.** A backend registers itself;
   there is no `implemented` flag to get wrong. It was a flag once, and it
   drifted on 14 methods — review page said ready, contract said nothing
   missing, compiler refused. Do not reintroduce a hand-maintained truth.

   The same rule has since claimed two more hand-written mirrors.
   `register_backend` now takes what the backend *produces* and merges it into
   the capability's `provides`, because those were two copies of one fact and
   they drifted the moment mechanics arrived — `creep` declared `strain_rate`
   while its backend produced `creep_life_fraction`, so a goal asking how much
   creep life was left resolved to nothing at all. And `Domain.publishes()` is
   asked rather than read off `PUBLISHES`, because several of those ports are
   conditional: a complication probability needs a stated tolerance, a gas
   pressure needs a free volume to rise in, and a port declared but never
   written comes back as NaN.

6. **A published port that reads an input must say so.** `CoupledModel` is
   `FEEDTHROUGH = "none"`, which is what breaks the algebraic loop between an
   engine and the model it drives - so the graph computes its outputs against a
   dictionary of *defaults* before any input is known. Anything a domain
   derives from a source it was handed must be listed in `Domain.FEEDTHROUGH`,
   or it is reported as zero while the derivatives use the real number: the
   same quantity in two places, disagreeing. Reading a quantity the model owns
   is not feedthrough; `input()` takes those off the state.

7. **Anything claimed is published.** `CoupledModel.outputs` walks `_layout`
   rather than naming groups. It used to name four, and any group added later
   had a port declared for it and nothing writing one - which comes back as
   NaN, not as zero.

8. **`Domain.LATE` is the only place ordering is allowed to matter.** Every
   domain adds into `dy`, so the order is irrelevant by construction. The one
   exception is a domain that reads `dy` - latent heat correcting dT/dt - and
   `configure` sorts those to the end.

9. **A constant nobody can set is a constant nobody has.** Physics being
   reachable from Python is not the same as it being reachable from the app.
   `Method.params` is the only channel the interview has: it is what
   `MethodDialog` renders and what a study keeps, so a knob that is not
   declared there cannot be set at all. `g4catalog.METHOD_PARAMS` is where
   they live, and `tests/test_gui_path.py` drives the real widgets to check
   every buildable method offers its own and round-trips them.

   The dialog *merges* rather than replaces. It used to rebuild the dict from
   the declared list alone, so a study written in Python lost every constant
   the catalog did not know about simply by being opened.

   What belongs to the *model* rather than to a method — the reaction set, the
   transient species, the G values, the diffusivities — is not a method
   parameter and has its own editor, `ReactionDialog`, on the Molecules step.

10. **A study carries the system it is about.** `Study.model` holds a
   `SystemSpec` dict, `save(path, spec)` writes it and `spec()` hands it back.
   A study names bodies and a model holds them, so the two were only ever
   openable as a pair in the right order. Files written before this still
   open — they have no model to give, and whatever geometry is loaded is used.

   The join between the two formats is where a round trip can quietly lose
   something. `tests/test_study_files.py` compares the object that went in
   against the object that came out, field by field, for all twenty.

11. **Everything visual comes from `theme.py`.** Warm paper ground, five accent
   hues each meaning one thing. The preview and plots read `CANVAS`/`CANVAS_GRID`
   from it — no literal colours outside the palette and the two series lists.

12. **A language model proposes; the catalog decides.** Nothing `g4autofill.py`
   reads back from a model reaches a `Study` without being checked against
   `g4catalog` — a quantity, a criterion, a load id, a body name, a method
   choice. What cannot be rescued is dropped and *listed* on `Draft.repairs`,
   which the dialog shows before anything is applied. Two ways to break this:
   passing a model's string through as an id because it "looked right", and
   swallowing a repair to keep the summary tidy. The second is worse — a
   correction the user cannot see is a wrong answer they will believe.

13. **A rule that overrides the model must be harder to satisfy than one
   that merely advises.** `stated_goal_quantity` replaces the model's own
   choice from the user's wording, so an over-eager pattern does not miss a
   correction — it destroys a right answer and files the damage under
   *Corrected*. It shipped with a bare `temperature` rule ahead of the
   compound terms, so "transition-temperature shift" and "does it embrittle
   past its transition-temperature limit" both overwrote a correct
   `dbtt_shift` with `temperature`. Compound terms are now tested first, and
   matched on the stem (`embrittl\w*`) rather than one spelling. When adding
   a rule here, write the wordings down as a list and test all of them: one
   phrasing passing proves nothing about the next.

14. **Whether a quantity can be had here is a question about methods, not
   capabilities.** A capability's `applies_when` says the phenomenon is
   relevant to a body; only the method's says the calculation can run on it.
   `temperature_max` comes from `heat/stack_1d` alone, which needs a body
   with a profile to resolve, while `heat` itself applies to everything - so
   a capability-level check answers yes for "how hot does the wall get at
   its hottest", the resolver then owns nothing, and the study has zero
   domains and one blocking question. `g4autofill.applicable_bodies` is
   per-method for this reason, and `obtainable_instead` substitutes only
   within the same capability and only when one candidate survives.

   Read provenance through `g4catalog.providers_of`, never off
   `Capability.provides`: backend registration is lazy, so the direct read
   describes a list still assembling itself. Done that way in
   `quantity_list` it left half the catalog looking ownerless and named the
   radiative model as the owner of `heat_flux` instead of the conduction one.

15. **A quantity carries its physics with it.** Choosing a goal's quantity
   chooses whatever capability provides it, so a name that merely sounds right
   imports a whole model. `power_output` reads like the obvious choice for "the
   power" and is provided by exactly one thing — the wind-farm wake model,
   whose `applies_when` is `always` — so asking it about a fuel pin resolves a
   Jensen wake inside a reactor, compiles, and runs. `quantity_list()` now
   prints the owning capability beside every quantity, and the question prompt
   says to reject one whose owner makes no sense for the system; together those
   moved Qwen off `power_output` and onto `neutron_power`. Neither is a
   guarantee — a tighter `applies_when` on `wake_field` is the real fix and
   belongs in the catalog.

16. **A macro step is physics, not plot resolution.** `dt` in
   `Study.schedule` is the interval an engine's inputs are held over and the
   only times anything is recorded — so it must be set against the fastest
   thing in the model, never as a fraction of the run. A ratio rule has no
   scale in it: `t_end/200` is a tenth of a second over twenty seconds and
   seventy-three days over forty years, and the second one reports a flat line
   with no warning, because a transient that is never sampled has not failed —
   it is absent. Measured on the excursion case, peak power comes back as
   *exactly* rated once `dt` passes the precursor timescale. Capabilities with
   an inherent short timescale declare it in `g4catalog` (`Capability.
   timescale`, seconds, `None` = not known and never = slow), and
   `Planner._check_clock` reports the mismatch rather than papering over it —
   forty years at a tenth of a second is 1.3e10 steps, so there is no step
   size that rescues it and pretending otherwise would be the lie.

17. **The system model is the user's; autofill only answers the interview.**
   `g4autofill` reads `SystemSpec` for body names and resolves against it. It
   must never write a volume, a mixture or a molecule — the geometry is
   described by the person who knows it, and a model that invents a plausible
   cylinder produces a study about something that does not exist. `Draft` has
   no field that could carry one, which is the point: the invariant is
   enforced by there being nowhere to put it, not by remembering not to.
   `tests/test_autofill.py` scripts a model that tries anyway and compares the
   spec before and after.

18. **An engine may only be iterated if it can be asked twice, or put back.**
   Solving a feedback loop between engines means calling each one several
   times for the same interval, which is a re-solve for a bridge that rebuilds
   its case from the request and a *second step* for one that carries state
   forward. The second kind would answer plausibly for the wrong span of time,
   and nothing about the number would look wrong.

   There are two honest ways through. `Block.repeatable()` — carry nothing and
   recompute, so the second answer is the first. Native bridges answer yes
   because each invocation copies the reference case into a fresh directory
   and starts at time zero. Or `Block.recoverable()` — carry something and be
   able to hand it over and take it back, so every sweep starts where the step
   started. Both are asked before the run, and a loop containing a block that
   answers no to both is refused by name, the same shape as invariant 5.

   The lifecycle underneath the second is `checkpoint()` before the first
   attempt, `rewind()` before every attempt after it, `restore()` if the step
   is abandoned or a run is resumed, and `commit(t0, t1)` once it is accepted
   — and the rule that makes it mean anything: **no advance a block makes is
   kept unless the step is committed**. A thrown-away sweep leaves no trace in
   the inventory, the shared composition, the step counter that decides when
   an engine next fires, or the surrogate fitted between calls.

   **`rewind` and `restore` differ on purpose**, and getting that wrong is
   what a later review caught. What a block *carries* goes back before every
   attempt, so each starts from the same physical state. What a block last
   *answered* must not: that is the iterate, and a loop converges by comparing
   each sweep against the one before it. Rewinding the answer too measured
   every sweep against the start of the step, so a field that was settling
   read as still moving — a one-step run converged and a two-step run ran out
   of sweeps a hair from its own fixed point.

   The built-in blocks that hold history say so too: `Delay`'s buffer,
   `Noise`'s generator, `Probe`'s extremes. Before they did, a `Delay` in an
   iterated step shifted its buffer once per *sweep* and delivered its signal
   early by however many times the loop went round.

   Depletion is the case that made this worth building. It burns a schedule
   and reports where it ended, so it can never be repeatable; with
   `carry_state` it is now recoverable instead, and can sit inside an implicit
   step. `tests/test_stateful_coupling.py` runs a burner through a loop that
   sweeps a dozen times per step and checks it burned four seconds in four
   steps, and shows the counterfactual: with the checkpoint removed the same
   loop does not converge at all, because each sweep answers about a fuel the
   last sweep already spent.

19. **A block's own clock is checked against the step it just took.** A block
   that tracks where its state actually is answers `state_time()`, and after
   every accepted step that is compared with the step boundary. An engine that
   advanced twice and reported once has a state at `t0 + 2·dt` while the
   system believes `t1`, and every later step would inherit the drift while
   every number stayed finite and every residual stayed converged. The native
   depletion answers it from its own arithmetic — when it started plus every
   second it has really burned — rather than by echoing what it was asked for,
   so the check can actually fail.

20. **A restart is the same run continued, not an approximation of it.**
   `Result.restart` carries the state vector, the held engine responses, every
   carried inventory and the shared compositions, packed so it survives JSON
   exactly — tuple keys and `Field` objects included, because a
   `(quantity, region)` key flattened to a string would reload into a
   surrogate that has never heard of that input and quietly refit itself.
   `System.run(resume=record)` continues from it, and a record written by a
   different model is refused with the difference named. Stopping at t = 2 and
   continuing to t = 4 gives bit-identical numbers to never stopping. A
   cancelled run leaves a usable record too, which is the case most worth
   having.

   Two things a review found missing from that, both since fixed. The record
   checkpoints *every* block, not only the ones that carry state across a
   step — a precompute engine carries nothing between steps and still holds
   the answer it was asked for once at the beginning. And a resumed run does
   not re-initialise: asking the precompute engines again at the restart time
   re-evaluated them there, so a time-sensitive one answered differently than
   it had, and the split run reached twice the right number.

21. **A body's matter has one owner, and it is shared.** A carried inventory
   used to belong to the engine that produced it, so the transport, the
   property lookups and the chemistry went on reading the study's fresh fuel
   while the fuel burned. `System.materials` is where a composition is
   published — with the time it describes and the block that wrote it — and
   read. Two engines claiming the same body is refused before the run, because
   that is a study that would count the same burn twice. A body nobody wrote
   reads as unknown rather than as unchanged: silence is not a claim that
   nothing happened.

   Publishing was only half of it, and for a while the only half built: every
   burned composition arrived in the registry and nothing consumed one, so the
   transport went on describing fresh fuel for the whole run. Now every engine
   call carries what the model agrees each body is made of — on the region
   snapshot as `nuclides`, and on the request as `materials` for a bridge that
   sees only JSON — and the OpenMC model builder prefers it over the
   connection's own fractions, which describe the fuel the study was written
   with. An engine is not handed its own inventory back: it has that in its
   carried state, and twice is once too many.

22. **A body's own gradient is a load, and a lumped body cannot carry it.**
   `constrained_1d` computes what a body's *mean* temperature does against an
   outside restraint. `gradient_1d` computes what its *profile* does against
   itself, which needs no restraint at all: the hot part wants to be bigger
   than the cold part and they are the same piece of metal. That stress is
   self-equilibrating - it integrates to zero force over the section, and it
   vanishes for a uniform temperature however hot. The two superpose; neither
   is the other. A body solved as one number is refused by name rather than
   given a gradient of zero, because zero is a number and looks like an
   answer.

23. **One expansion, read by everything that needs it.** A gap narrowing and a
   body growing are the same movement, and `face_movement` is the single
   function both read - the mechanics to report a displacement, the contact to
   know whether it has closed. Computing it twice would put two numbers for one
   movement in front of the user and they would drift the first time either was
   touched. The elastic constants are absent from it, and that is a result
   rather than an approximation: for a solid cylinder in plane stress the
   `(1+nu)` from the strain and the `(1-nu)` from the free-surface condition
   cancel exactly.

   **Sharing the function is not the same as agreeing.** A review caught this:
   both callers pass their own expansion coefficient and their own reference
   temperature, so one shared helper can still return two different movements
   for one body. A study that sets them differently is describing the same
   metal growing two ways, and the gap that closes would not be the
   displacement that is reported - so the mismatch is refused before the run.

24. **An average of an exponential is not the exponential of the average.**
   A reaction rate is exponential in temperature, so a body solved as a
   profile does not react at the rate its mean gives - below `Ea/2R`, where
   the rate is convex, it reacts faster, by a factor that depends on the
   activation energy and the spread and is routinely a hundred; above it the
   curvature turns over and the same spread makes it react slower, which is
   why `rate_ratio` is reported unclipped rather than as a number that is
   never below one. `chemistry.local_kinetics` sums the rate law over the
   cells the heat method is already solving; `chemistry.kinetics` is the same
   law at one temperature and is right only for a body that really is one.
   Neither is a refinement of the other. The heat a step releases goes into
   the cell that released it for the same reason: spreading it by volume would
   put most of it where it was not made. What stays uniform in that method is
   the *composition*, which is an assumption rather than a result - and where
   it is not good enough, `species_field.cell_inventory` holds an amount per
   species per cell and `chemistry.cell_kinetics` consumes what is in front of
   it. Those are the two ends of one range: raise the diffusivity on
   `species_field.transport_1d` and the local answer walks back onto the
   well-mixed one.

25. **One interface, one area, one power - and a diagnostic measured on both
   sides.** A stream and a wall exchange over one surface. When the stream
   carried its own wetted area and the wall used its face, the two exchanged
   different powers while the residual - reconstructed twice over from the
   stream's own numbers - reported zero either way. A diagnostic that cannot
   be nonzero is not a check. So the wall side is now read off the wall's own
   boundary term, and an area the boundary cannot represent is refused before
   the run rather than averaged over.

26. **A supplied zero is not a missing value.** A stated default is for when
   nothing supplies a quantity, and "nothing supplies it" is a different fact
   from "something supplies zero". A pump that trips reports zero flow, and
   falling back to the stated flow left forced cooling running through the
   trip. `CoupledModel.supplies` answers the question the arithmetic cannot:
   the System tells each block which of its inputs are wired, because a block
   cannot see the graph.

27. **What is assumed reaches whoever reads the answer.** A limit in a
   docstring is read by whoever edits the code. `Domain.assumptions(model)`
   puts it on the study instead, and only where the study leans on it - a wall
   of every possible caveat is how a real one gets missed. Local chemistry
   says it holds one composition per body; a modelled gap says its floor is
   not contact - and where a contact model *is* solving what happens past the
   floor, that second note is not printed, because printing it would be
   telling the reader the opposite of what is true. Neither is a defect; both
   decide whether an answer means anything.

28. **Both sides of an interface describe the same two points.** A stream
   against a wall exchanges with the wall's *surface*, not its mean and not its
   outermost cell centre - those are three different temperatures and the
   difference between the last two is the half-cell drop, which is tens of
   kelvin on a coarse mesh. And the fluid temperature the wall is handed is
   *defined* as the one that makes the wall's loss equal the stream's gain, so
   `interface_balance` is a residual at rounding rather than a tolerance to
   pass. When a balance can be made an identity, make it one: a check that can
   drift is a check that will.

29. **A converged coupling reports its residual.** A coupled answer without one
   is an assertion. `Result.coupling` records the sweeps and the residual left
   at every boundary, and a loop that runs out of sweeps raises rather than
   returning the last guess — the number a diverging iteration is sitting on
   looks exactly like a converged one. A tolerance below an engine's own
   stochastic noise is unreachable by construction, so a Monte Carlo engine in
   a loop fails on sweeps rather than converging, and that is the correct
   behaviour rather than something to paper over.

30. **A field says whether it is a total or a local value, and is never
   guessed.** The app's own quantities disagree: `heat_source` is a total in
   watts, `temperature` is a temperature. So `Field.kind` has no default, a
   field that does not say is refused, and the two are remapped differently —
   a total is spread over the source cell it came from, a local value is
   averaged over the target cell it lands in. Both preserve what the field
   describes exactly, which is the only reason handing one to an engine that
   divides the body differently is safe. A field and its scalar that disagree
   by more than 1e-6 are refused rather than reconciled: that is almost always
   watts against watts per cubic metre, and both numbers look reasonable.
   `tests/test_fields.py` holds the arithmetic; `check_openmc_profile.py`
   proves it against a real transport run, where eight mesh bins sum to the
   cell tally exactly.

31. **An engine that carries state declares it, and gives up being repeatable
   to get it.** Every bridge rebuilds from its request, which is what makes
   "previous run files are never reused as new results" enforceable and what
   lets an implicit coupling re-ask it. A depletion cannot: an inventory is
   the answer to everything before it. So `carry_state` on the connection is
   the one deliberate exception, `Adapter.carries_state()` is asked rather
   than guessed, and `repeatable()` derives from it. What that no longer
   costs is the loop: since stage 5 such an engine takes part by being put
   back between sweeps, and what invariant 18 still refuses by name is a
   bridge that can be neither re-asked nor restored - one holding a case
   directory, a written restart file, or a seed it advances itself, which
   says so through `Adapter.recoverable()`. Two silences are errors rather than
   conveniences: an engine that carries state and answers without any would
   restart from the beginning next call, and one that returns state without
   declaring it would have that state computed and thrown away. The carry is
   emptied at every `configure`, which is once per run - a second run
   inheriting the first one's inventory is the worst kind of wrong, correct
   until somebody runs the study twice. `tests/test_engine_state.py` scripts
   both silences and the second run; `check_openmc_carry.py` shows five
   carried two-year steps landing bit-identically on one ten-year schedule.

32. **A quantity's name and unit are a contract, and a body with a profile has
   to say which number it means.** Two failures of the same kind, both found by
   reading rather than by anything going wrong. `HeatStack1D` published the
   watts leaving its face straight into `heat_flux`, which the catalog defines
   in W/m2 - right only for a face of one square metre, and out by 3.7x on the
   slab it was checked against. And anything asking a profiled body for "the
   temperature" got node one, which is a face: for a wall heated on that face,
   every rate in the model was the hot-face rate reported as the body's.

   So a catalog unit is now something the publisher converts *to*
   (`BlockDomain.convert_output`, given the region, because a face area is not
   a constant), and the profile-to-scalar step is a named reduction the owner
   declares - `mean` by default, `front` for the old behaviour, and the
   published port is the same number the physics reads by construction. Where
   the two differ they are separate quantities: `face_power` in watts beside
   `heat_flux` in W/m2. `tests/test_physical_contract.py` checks both on a
   deliberately non-unit-area slab, where the old code could not have been
   caught by any test that assumed one.

33. **A body's amount of something is one state, whatever shape it has.** An
   inventory can be held per species for the whole body or per species per
   *cell*, and from a base index the two are indistinguishable: a spatial
   inventory's first slots look exactly like a body-wide one. Nothing fails if
   a domain reads them that way - the run completes and the reaction consumes
   an eighth of the material it should have.

   So every consumer goes through `CoupledModel.body_moles` / `cell_moles` /
   `spread_moles` rather than through `find` plus an index, the body-wide total
   is a *sum over the cells* and never a second state, and a domain that has
   not been read for this is refused rather than adapted: the default is
   `CELL_MOLES = False` and `_check_cell_inventories` stops the study with the
   alternative named. A domain written next year is refused, which is the
   direction that error should point.

34. **Transport is a flux across a face, evaluated once.** Every internal face
   gets one number, taken out of one neighbour and added to the other, so a
   closed body's inventory cannot move and an open one changes by exactly what
   crossed its two surfaces. Written that way rather than as a divergence per
   cell because a scheme that leaks slowly is indistinguishable from chemistry
   that is running slowly, and only one of those is a bug you would go looking
   for.

35. **A reaction stops as a whole, or not at all.** A cell that runs out of a
   reactant gets an extent of zero for every step needing it, rather than
   having the negative species clipped and its partners left running. Clipping
   one slot of a stoichiometric balance is a repair that breaks the thing it
   is repairing: `tests/test_local_composition.py` checks consumed against
   produced to 1e-12 of the amount, which is the assertion that would have
   caught it.

36. **One event, one number: the gap that closed and the pressure behind it.**
   `HeatStack1D.free_gap` hands out the free-expansion width, and
   `contact.elastic_1d` turns exactly that overlap into a pressure. Neither
   recomputes the other's arithmetic, so `gap_closed` reading 1 and a contact
   pressure appearing are the same instant rather than two thresholds free to
   drift apart. The same rule put the traction into the stress through the
   contact domain rather than letting the mechanics work out its own.

37. **A table that states how something *changes* may not be quoted in
   absolute units.** `material_state.local_mixture` reads a molar heat
   capacity table as a ratio - the body's own material sets how many joules
   per kelvin a cell has, the table says how that moves as the cell turns into
   something else - and everything in it is a multiplier for that reason.
   Kirchhoff's law then carried the reaction enthalpy to the cell's
   temperature using the table's *absolute* joules, which is a different unit
   from the capacity the temperature equation was using beside it.

   Nothing failed. Every species balanced, every stoichiometric invariant
   held, and an insulated closed body quietly drifted 0.63% in total enthalpy
   because two consistent statements about heat capacity were not the same
   statement. It is only visible in a conservation check made of *energy* -
   `tests/test_local_composition.py`'s adiabatic body, which now holds to
   1.1e-7 with the scaling and to 1.6e-16 in the constant-property limit.
   `MaterialLocal.enthalpy_scale` is that ratio, handed out so the next caller
   does not have to rediscover it.

38. **An answer that cannot say what it is worth is not finished.** A number
   from a discretised model is the physics plus an error that depends on how
   finely the body was cut, how long the steps were and how hard the coupling
   loop was made to work - and none of those three is visible in the number.
   `converge` runs the study at several resolutions and reads the differences,
   because the differences are where the information is. Three rules keep it
   from being arithmetic that looks like evidence: an order *above* the
   scheme's formal one is noise and is refused, an order *below* it is a real
   property of the observable and is kept (`temperature_max` reads a cell
   centre, which is half a cell from the face, so it is first order however
   good the field is), and a ladder that diverges claims nothing at all.

39. **Discretisation, noise, uncertain inputs and missing physics are four
   things, and one number is none of them.** `g4qualify.Estimate` holds them
   apart and names which dominates, because a study whose mesh band is 0.01%
   and whose material data is 20% is not improved by a finer mesh. The fourth
   has no magnitude and is never given one: it is the list of assumptions the
   methods stated, and inventing a size for it would be the exact failure the
   module exists to avoid. In a `converge` study the two kinds of `vary` entry
   are what separate the first from the third: a list of levels on a
   discretisation setting is a ladder, a distribution on a physical input is
   sampled at the study's own settings, and refining a mesh underneath an
   unmeasured film coefficient does nothing about it.

40. **A difference below the solver's own tolerance is not a difference.** A
   steady body refined in *time* gives three answers agreeing to nine figures
   and disagreeing in the tenth, and an order taken from those is arithmetic on
   the integrator's rounding. `Ladder` carries a floor - the study's `rtol`
   times the answer - and below it reports the knob resolved and offers **no**
   order rather than a wrong one, because nothing downstream can read what is
   not there. Without it the report accused a knob that had simply finished of
   diverging.

41. **Converged, balanced, and stated - or it is not qualified.** Each alone is
   a claim somebody could believe too much of. `Estimate.qualified` asks for all
   three, and for reproducibility where it was measured; where it was not it
   answers `None` rather than True, because a claim nobody checked is not a weak
   claim, it is not a claim. Refinement's *price* is reported beside them: 873 s
   at forty cells growing as h^-1.68 means the next halving costs 2790 s, and
   that is half of what a person deciding whether to refine needs to know.

42. **What produced a number travels with it.** Every native bridge returns a
   `provenance` object - the solver and its version out of the solver's own
   banner, the data library it read, the seed - and `Result.provenance`
   carries it out of the run. The library belongs there as much as the code:
   the same OpenMC model against ENDF/B-VII.1 and ENDF/B-VIII.0 gives two
   different eigenvalues, both correct for what they read, with nothing in the
   answer to say which. A solver that says nothing about itself is recorded as
   having said nothing, which is a worse record than a version and a much
   better one than a guess.

43. **A local identity is not a conservation check.** Every balance in this
   app before the ledger was one piece agreeing with itself: an interface's two
   sides, a stack across its own faces, a network's own stoichiometry. None of
   them can see the *integration* - the steps that were rejected, the sweeps
   rewound, the restart that put the state back - because that is a property of
   the run and not of any domain. `conservation.ledger` integrates the boundary
   alongside the physics and compares it against what the body *holds*,
   computed from the state. From the derivative it would be an identity again
   and would read zero however badly the run went; from the state it is a
   measurement, and it grows by three orders of magnitude when the integrator
   is loosened by eight while the answer does not move.

44. **Two uncertain inputs are not independent unless somebody said so.**
   Drawing correlated inputs apart understates the spread where they reinforce
   and overstates it where they oppose, and the answer looks equally confident
   either way. A `vary` entry states a rank correlation and Iman-Conover
   induces it by *reordering* the draws, so every marginal is exactly the one
   declared. Correlations that cannot all hold at once are named rather than
   silently dropped back to independence, which would answer a question nobody
   asked.

45. **A distribution of an amount is not a distribution of a value.** Watts
   spread over cells is the watts *in each cell* and its scalar is their sum;
   a temperature spread over cells is the temperature *there* and its scalar is
   their average. Declaring one and shaping the other is wrong by however many
   cells the body happens to have, and it survives every check made of the
   physics: the profile has the right shape, the catalog still reads W, and the
   number is simply too big. A `heat_source` shaped as a local value published
   a mean in W/m3 onto a port meaning watts and took a body to 10578 K instead
   of 460. The catalog declares which quantities are amounts and a field whose
   kind contradicts its quantity is refused, in both directions.

46. **A benchmark can be manufactured when one cannot be found.** Choose the
   answer first, substitute it into the governing equation, and the source that
   would have produced it falls out. Then the code has to give that answer back,
   and the error - the real one, not a Richardson estimate - has to fall at the
   scheme's formal order. It needs no experiment, works in any geometry, and is
   the only way this app has of saying its solver is right rather than
   self-consistent. It is *verification* and never validation: it says the
   equations are solved correctly and nothing at all about whether they
   describe a fuel pellet.

47. **A value's shape is its rank, and a rank is a class.** A `Port` says what
   it carries - a `scalar`, or a `profile` that travels as a `Field`, whole - and
   each rank in `g4system.RANKS` knows how to check, pass, relax, compare, pack
   and record its own values. The code that moves values - gathering inputs,
   algebraic loops, iterated couplings, restart records, results - never looks
   inside one, which is what lets a new rank arrive without touching that code.
   A wire between a profile and a number has to name its reduction (`sum` for
   an amount; `mean`, `max` or `min` for a value) and is refused at validation
   otherwise, as are a number into a profile, a reduction with nothing to
   reduce, an offset on a profile, and two supports or two frames on one wire.
   What this prevents is the failure the old architecture was built on: a
   shape silently turned into its mean on the way through, with nothing to say
   it happened.

   The declarations are held to the values as well, which is what a review of
   the stage found missing. A field whose direction contradicts its port's
   `frame` is refused where it is consumed, received from an engine or
   recorded; a required input whose producer was asked and sent nothing stops
   the run, while an engine not yet called or a loop's first seed does not; an
   iterate that changes its kind, direction, body or measures is not reported
   as converged; and a reduction checks the field before it reduces it.
   `tests/test_typed_ports.py`, section 4.

48. **Several slots are not cells.** A state group can hold several numbers per
   body without those numbers being places in it: a vacancy and an
   interstitial concentration, a neutron population and its precursor groups,
   a membrane's gating variables. Laid out along a depth they make a profile
   that looks entirely plausible and describes nothing. Only an owning domain
   that says where its cells are and how much of the body each one holds -
   `cell_axis` and `cell_measures` - has cells, and
   `CoupledModel.bodies_in_cells()` is the one question everything asks:
   profile ports, recorded fields and qualification alike. The first version
   of typed ports got this wrong, and the old side channel, since retired, had
   been getting it wrong in 9 of the 27 shipped studies.

49. **The core imports without NumPy.** A solver worker runs under the solver
   runtime's own Python and imports `g4engine`, and through it `g4blocks` and
   `g4system`, and Ubuntu's `python3` has no NumPy. Those imports are guarded,
   a run attempted without the numerics raises `Unavailable` rather than
   failing at import, and `AWorkerNeedsNoNumPy` in
   `tests/test_sparse_jacobian.py` imports the worker with both packages
   blocked.

50. **A declared Jacobian pattern costs time when it is wrong, never
   accuracy.** A block or domain says which states each of its derivatives can
   depend on (`Block.jacobian_pattern()`, `Domain.jacobian_pattern(model)`), and
   a model is solved sparse only if every domain in it declares. The columns
   are coloured from that pattern and the result is probed against a directly
   perturbed state; a pattern that misses a dependence fails the probe, and the
   rest of the run builds dense Jacobians and says why. An undeclared coupling
   is paid for in seconds and never absorbed into an answer - so a pattern may
   be too wide, and is never trusted to be narrow.

51. **A small band is not a resolved mesh.** A convergence study on a model that
   divides no body into cells can only refine time, and its band - often a
   millionth of a per cent - is time-step error, not a statement about space.
   `Estimate.space()` says which it is - `refined`, `lumped`, `unrefined`, or
   unknown - read off the compiled model, and the converge summary says it in
   words. It sits beside `qualified()` rather than inside it, and the sweep over
   the shipped studies is where a mesh that no ladder refined, or a study that
   cannot say, is a failure.

52. **A check that nothing runs is not a check.** Every `check_*.py` is listed
   in `tests/run_engines.py`, and `test_engine_runner.py` fails if one is not.
   A check is skipped only when what it needs is absent - asked of the
   adapter's own `available()`, in the interpreter the check runs under - and a
   check whose solver is present and which then fails is a failure. A runner
   that skipped a broken check would be worse than none, because it would say
   the bridge was fine.

53. **Values on a mesh cross to another mesh only by a mapping the wire
   names.** A `mesh_field` port carries a `g4meshfield.MeshField` whole. A
   reader that holds a mesh of its own (`Block.input_mesh`) receives a value on
   any other mesh of the body only through `Connection.map`, and the run is
   refused without one; the compiler refuses a study with a mesh at both ends
   of an engine wire and no `map` in the consumer's parameters. The constraint
   is held to the field's kind - `conservative` only for a total, `consistent`
   only for a value, `scaled-consistent` for either - and the two meshes must
   share geometry, frame and support. A profile and a mesh field never turn
   into each other on a wire. What this prevents is stage 2's failure one
   dimension up: an interpolation nobody chose, reading as the answer.
   `scaled-consistent` has a domain, and a component outside it is refused:
   a net integral under a tenth of its absolute integral, or an interpolated
   integral that is zero or of the other sign, gives a scale that is noise,
   infinite or inside out.

54. **A carry reports what it left open, measured on what came back.** Every
   mapped wire records `<block>.<port>.transfer_balance`, a catalogued
   residual, so it lands in `Result.balances`. For `conservative` it measures
   the mapper - a dropped point shows. For `scaled-consistent` the scaling makes
   it exact by construction, so it is not the evidence; `transfer["scale"]` is,
   because it says how far the interpolation's integral was off before it was
   corrected. Do not quote a residual that is exact by construction as a check
   on the method.

55. **One mesh per body per engine per run, decided in the app.** An engine
   that solves on a mesh of its own is asked for it once
   (`Adapter.mesh_for`), when a mesh field first arrives; the values are
   carried onto that mesh and the worker is sent both and solves on the mesh as
   given, never re-meshing. An engine that answers on a different mesh from the
   one it was sent is refused, and so is an iterate that arrives on a different
   mesh from the one before it - comparing the two would put a mapping's error
   inside a convergence test. "The same mesh" means everything a value on it
   depends on: geometry, frame, support, cell type, points, cells, every stated
   measure, and the named faces with their areas. A cloud's measures cannot be
   recovered from its coordinates, and leaving them out let two clouds holding
   different amounts of body pass as one (stage 3 review, F1).

56. **The mapper maps; the orchestrator keeps the clock.** preCICE is used for
   its mappings and for nothing else: one serial-explicit window per carry, no
   acceleration, no time interpolation, and two processes, because two
   participants in one Python process hang. The constraint rules, the scaling
   and the residual are `g4mapping`'s, because they are this app's contract.
   Without preCICE a mapped study is `Unavailable`, not wrong.

57. **A mesh and a mesh field are values, and nothing is cached on an
   object.** Their points, cells, measures and values are tuples, their faces
   read-only mappings, a carried field's `transfer` is read-only, and neither
   class accepts an attribute being set - a changed field is a new one,
   `with_values`. The mapping cache is keyed on `MeshField.digest()`, computed
   from the contents at each carry, so it holds even against a change made
   around the class. The first version said "treat it as immutable", gave out
   a list, and answered a field changed in place with the previous carry and
   its closed residual (stage 3 review, F2). `tests/test_mesh_fields.py`,
   section 5.

58. **A bridge hands back the field; the study names the number.** A field
   holds more than one answer to "the stress in this part" - the largest, the
   mean over a face, the value at the bolt hole - and a bridge that picks one on
   the way out makes a choice nobody can see. So bridges return what the solver
   computed, at every place it computed it, and the number beside a field is the
   one it stands behind whatever the mesh - an amount's sum, a value's mean by
   measure - made by the app, not the bridge. Any other number is an operator a
   study names in `g4reduce`'s grammar: on a goal (`Goal.reduce`, compiled into a
   `g4blocks.Reduction` after the field, whose signal alone answers the goal) or
   on a wire (`Connection.reduce`). A goal on a value an engine answers on a
   mesh that names no number is refused; an amount has one number, its sum, and
   is not asked. The operators are held to the field's kind: the largest, a
   mean or a value at a place of amounts per location depends on how finely the
   body was cut. A tensor has no one number and no profile, so it gets a mesh
   port and nothing else (`Quantity.components`). A connection that still names
   a reduction is refused and told where the choice went. A number is asked
   for at every evaluation of the graph, so `g4reduce` remembers it against
   the field's digest and the rule; the `Reduction` block itself carries
   nothing between calls, and `test_review_stage5`'s audit of run-time
   attributes holds it to that. A block's name carries a digest of the
   quantity, the body and the rule as written (`g4reduce.identity`), and a block
   is shared between goals only when it is that same number: bodies whose names
   differ only in punctuation once shared one (stage 4 review, F1). A field an
   OpenFOAM case wrote at its final time is placed on the mesh of that time, each
   polyMesh file read from the latest time directory that wrote it (F2). `tests/test_reductions.py`;
   `tests/check_calculix_field.py`.

59. **A value at a place is preCICE's to interpolate.** `probe(x, y, z)` is a
   consistent carry onto a mesh of one point through `g4mapping`, by
   `linear-cell-interpolation` unless the probe names another method. Point
   location and a linear element's shape functions are what writing it here
   would take, and the roadmap's tripwire names those. A place further from
   every point of the mesh than its largest cell is across is refused as outside
   the body; a place within one cell of a surface is answered from the nearest
   cell, which is said rather than prevented.

60. **An uncertainty carries its covariance or says it is a bound.** A sum of
   Monte Carlo bins is not as uncertain as its bins' variances summed, because
   one history scores in several bins and a statepoint keeps no covariance
   between them. The deviation of a tally over the whole body carries it in its
   own batches, so a profile's number takes that deviation where the connection
   names such a tally; where it does not, the bins' deviations summed are an
   upper bound whatever the correlation, and the log says it is one.

61. **A reader that holds cells takes a field where it arrives.** OpenMC holds
   transport cells, not a mesh of a body, so a temperature on another solver's
   mesh is not carried onto a mesh for it: `Adapter.mesh_as_given` says so, the
   field arrives as it is, and the worker averages it by volume onto each named
   cell, with OpenMC's own geometry deciding which cell each mesh cell's centre
   is in. A wire into such a reader that names a map is refused - the map would
   have nowhere to carry the values - and a named cell that holds no part of the
   mesh is refused rather than left at a temperature nothing computed.
   `tests/check_openmc_fields.py`.

62. **A discretisation has one copy.** Heat through a body, matter diffusing
   through it and a current crossing it are `g4fem`'s operator with different
   coefficients. A domain states the coefficient per element, the capacity,
   the faces and what each face does; it never writes a conductance, a volume or
   a face area. `heat.stack_1d`, `species_field.transport_1d` and
   `joule_heating.spatial_1d` each used to keep their own, and two of the three
   disagreed about a curved body - once by a quarter. Something that moves
   through the same cells asks the heat's owner for its stack
   (`HeatStack1D.stack_of`) and builds its operator there, so the three share
   one mesh as well as one assembly. Advection is the one exception, kept as an
   upwind face flux in the species domain on the backend's face areas, because
   a Galerkin form of it oscillates on the fronts it exists to carry.
   `tests/test_fem_backend.py`; `tests/domain_snapshot.py`.

63. **A face reports everything that crosses it.** What crosses a held face is
   its reaction - the whole row of the operator at each of its nodes, less what
   a film or a stated flux already put there - and not only the edges that
   reach a free state. A body one element thick has no free states at all, and
   counting those edges alone reported nothing crossing either face while heat
   ran straight through; a balance of zero cannot tell that from two flows both
   dropped. Two faces that meet at a node hold it at one value: equal ones are
   accepted whichever order the faces were named in, and different ones are
   refused naming both faces and the node, checked at every call because a held
   value may be a number the model is producing (stage 5 review, F1 and F2).

64. **The element is scikit-fem's, and a stack is laid out where a shell
   conducts straight.** `g4fem` integrates nothing by hand: the stiffness, the
   volumes, the face areas and the film matrices are scikit-fem's forms, applied
   as one coupling per pair of nodes - a linear element's rows sum to zero - so
   every exchange is conservative by construction. At ndim = 1 the elements run
   between cell centres in the depth for a slab, ln r for a cylinder and -1/r
   for a sphere, where a linear element's stiffness is the exact conductance of
   the shell between two radii. Linear elements on the radius itself give
   `k pi H (a + b) / (b - a)`, not the logarithm, and would have moved every
   curved stack's numbers. A potential lives at a stack's faces, on elements
   that are its cells; at ndim = 3 everything lives at the vertices of the
   tetrahedra, and the same `Operator` does the same calls.

65. **A stack's surface stores nothing, and passes on what its face
   exchanges.** A held face is a held node. A face with a film or a stated flux
   is a node with no capacity, so at every call its balance is solved for what
   it hands the cell beside it: the half cell and the film in series, a stated
   flux whole even with nothing conducting, and exactly zero when nothing is
   exchanged rather than the difference of two equal numbers. An insulated face
   is not there at all. At ndim = 3 a film is scikit-fem's facet mass matrix on
   the face's vertices and a flux its facet load, both integrated over the
   triangles the mesh gives for that face; a face known only by its points is
   refused.

66. **A picture is drawn from one implementation of the geometry.** The cut, the
   shell, the scales and the ramps live in `g4viz`; `g4viewui` and `g4report`
   are two renderers over them. A second copy of the cut in the window would
   agree with the report on the day it was written and drift afterwards, and
   the two would then show one run two ways.

67. **Nothing draws a field with more than one number per place.** A stress
   tensor is six numbers at every node in one flat list; read one per point, it
   draws the wrong numbers in a convincing picture. `_point_values`, the cut,
   the shell, `value_span` and both volume functions refuse such a field, and
   every view reads it through `as_scalar` first and puts the name of what it
   drew - von Mises, magnitude, a component - on the picture. Von Mises is
   offered for stress only; on a strain tensor its formula gives a number with
   the wrong meaning and the right units. The VTK export carries the whole
   tensor with its component names, in VTK's own symmetric-tensor order.

68. **A colour means one thing for a whole run.** A field played through time
   is scaled once over every instant it was recorded (`value_span`), so moving
   the time bar moves the field and not the scale under it. `SEQUENTIAL` is for
   how much, `DIVERGING` for which side of zero, `SERIES` for which signal, in
   a fixed order that is itself the colourblind-safety property - reordering it
   breaks what was measured.

69. **An export is exact, and never invents geometry.** A `.vtu` or a CSV reads
   back as the numbers that went in, and a `.vtu` carries the cell measures,
   which every weighted question asked in ParaView depends on. A profile - cells
   along one direction of a body in its own 0-to-1 coordinate - goes out as a
   table, not as a mesh: giving it a place in space would be the reduction
   stages 2 to 5 removed, done in reverse.

70. **A shape travels on a wire, and the number it belongs to comes from the
   same place.** A distribution goes from one block to another on a profile
   port and nowhere else: no block is handed a lookup, and no model asks an
   engine for its shape. `System._wire_shapes` draws the profile wire beside
   every number whose two ends both have one - again at every check, marked
   `derived`, never saved - so a hand-built system gets what a compiled one
   gets. Where an engine's number reaches the coupled model through its
   surrogate, which `CoupledModel.input` asks before any wire, the compiler
   wires that engine's shape in the order the surrogates are asked, so one
   engine answers both; the lookup this replaced took the number from the first
   engine producing a quantity and the shape from the last. Between calls the
   surrogate moves the number and the shape is scaled to it
   (`CoupledModel.shape_of`), so the two reduce to the same watts at every
   evaluation, and at a call the factor is one. What the model derives cell by
   cell and has no port for - reaction heat, stress, the inventory - is kept in
   `recorded_fields` for the record and read by nothing (stage 5b).

71. **A boundary has one contract whoever solves it, and a steady solve with no
   answer gives none.** Where two held faces meet at different values the
   meshfem bridge refuses, or applies the connection's `edge_precedence` -
   the first face listed that holds a node keeps it - and it does so before
   either backend runs, with `g4volmesh.resolve_held` and
   `g4fem.Operator._agree` keeping the same rule; `check()` catches two stated
   numbers on faces that meet from their names alone. A CalculiX deck that a
   precedence settles holds each node once rather than relying on the order of
   its lines. A steady
   solve checks every connected part of the body for a held node or a film
   above zero, and its own residual afterwards; a mesh refuses a point no cell
   uses; the reaction at a node two held faces share is split by their areas
   there; and a coefficient that is negative or not a number is refused. Each
   of these is the first way a painted face or an imported part would fail
   (second review of stage 5).

---

## Where it stands

```
catalog        50 capabilities, 82 methods, 133 quantities, 7 engines,
               9 external loads, 16 criteria         <- frozen until stage 8
native bridges 6: Cantera, OpenMC, CalculiX, OpenFOAM, pycalphad, and meshfem,
               which meshes the app's own geometry; Geant4 runs through g4field
buildable      72 of 82 methods                      <- the honest number
study types    15 of 15 execute
domains        66 registered
ports          scalar, profile and mesh_field ranks; a goal or a wire names
               the number it wants of a field; a shape travels on a wire
core           NumPy and SciPy; structured sparse Jacobian; LAPACK to 64
               states, SuperLU above; a 10,000-cell plate in 14.9 s
fem backend    scikit-fem, as g4fem: one operator under heat.stack_1d,
               species_field.transport_1d and joule_heating.spatial_1d, and
               the same operator on tetrahedra, which a study reaches through
               meshfem's backend option
conservation   3 declared residuals: interface, energy, element
materials      68 molecules, 44 ready-made materials, isotope-aware
visual output  every rank a run records drawn in the app and written out:
               an HTML report, VTK for ParaView, CSV; see VISUALS.md
tests          51 regression groups; 25 solver and slow checks with a runner
               of their own; 22 scenarios with 153 checks
real solvers   every check passes on this machine - the six bridges and
               Geant4 11.4 - plus a manufactured-solution benchmark
runtimes       native, docker, wsl
studies        27 files, each carrying its own model: 4 to 41 states, median 8;
               1 divides a body into cells; 0 use an external solver. All 27
               resolved for a shortened run, reproducible, and with stated
               assumptions - 26 of them resolved in time alone
settings       367 method parameters, all reachable from the interview
roadmap        ROADMAP.md: stages 0-7 done (6 as its part A, 6b its parked rest;
               7 on 4 October); 7b next
```

Buildable means a domain or a stated source exists. The fourteen that are not
are described in the catalog and marked not built — deliberately, so the
breadth is visible without the app pretending. Eleven of the fourteen are
satisfied by pointing at an external program (`fem`, `cfd`, `openmc`, `geant4`,
`cantera`, `thermo`), which is a configuration question rather than missing
physics. What is genuinely absent is `neutronics.few_group`,
`radiative_exchange.view_factors`, `cost.itemised` and `waste.inventory_based`.

The catalog grew a twelfth field, `biology`, because carrying a computed dose
through to what it does to something alive had no vocabulary at all.

---

## What is not done

The largest gaps are the roadmap - stage 5 onward exists because of them - so
they come first, and nothing further down this list should be mistaken for the
main problem.

1. **A study reaches the backend in 3-D for one body, and no shipped study
   does.** `meshfem`'s `backend: "g4fem"` runs the app's own finite-element
   backend on the mesh it builds from the geometry, and
   `examples/engines/meshfem_fem_study.json` is the saved study that does it -
   one primitive body, held faces, goals naming their number. What it is not
   yet: a CAD part with painted faces (stage 6), a study in `studies/` (frozen
   until stage 8), or anything but conduction. `heat.stack_1d` stays one
   direction. Linear elasticity is not in the backend at all, on purpose:
   mechanics inside the model is lumped, and CalculiX does it on a mesh.
2. **A shape between two calls is held, not recomputed.** Since stage 5b a
   surrogate's number and the shape behind it stay one answer: the engine's
   last shape is scaled to the surrogate's number. That is right for a power
   that moves and a distribution that does not; a distribution that moves
   between calls - a flux peak following a control rod - needs the engine
   called more often, as it always did. The conduction bar takes a profile, not
   a mesh field: it is one line through a body, and a mesh field reaches a line
   only by a projection nobody has stated. Also left by stage 4: OpenFOAM's
   cell fields (patches only), OpenMC's per-bin uncertainty on a mesh field,
   and quadratic CalculiX elements.
3. **Almost everything is lumped.** Mechanics, corrosion, ablation and
   combustion exist, and every one of them has one value per body; 26 of the 27
   shipped studies divide no body into cells at all. A stress field, a char
   front, a melt pool or a hot spot on a die cannot exist in a body with one
   temperature. `heat.stack_1d`, `species_field.transport_1d` and
   `joule_heating.spatial_1d` resolve one direction on one finite-element
   backend since stage 5, and that backend is what a second and third direction
   would use.
4. **The two halves of the app meet in three engine examples, not yet in a
   shipped study.** One of 28 shipped studies uses an external solver (study
   28). Of the 27 engine examples (`examples/engines/*study*.json`, the set
   `test_coupled_study` counts), three use an engine and an internal domain
   together: `pellet_study.json` and `slab_too_hot_study.json`, the two of
   25 at stage 8's opening (a237812~1; two of 26 at 9e6875a), and stage
   8's own, the free run
   (`krusty_free_run_study.json`), where PointKinetics and the ledger run on
   one clock with g4fem and CalculiX. Counted by a non-empty "domains" list,
   whether or not the file names an engine, six of the 27 use a domain.
5. **Validation is at zero.** Verification is thorough - closed forms,
   manufactured solutions, Godiva - and no study has been compared against a
   measurement. Stage 9, and never with reference values written from memory.
6. **Spatial neutronics.** `PointKinetics` assumes the flux shape holds, which is
   wrong wherever the shape is the story - a rod worth dollars, a loosely
   coupled core. `neutronics.few_group` is unbuilt and the catalogue is frozen,
   so the shape should come from an engine.
7. **Fatigue has no cycle counting.** `fatigue.miner` takes a stated amplitude
   and rate. Reducing a real load history to those two numbers - rainflow
   counting - happens outside the app.
8. **Resonance self-shielding.** Cross sections are thermal (2200 m/s) with a
   1/sqrt(T) correction, per isotope, resonance absorbers excluded. For U-238
   and Gd that is where most of the absorption actually lives.
9. **No uncertainty on material properties.** A provenance tier is not an error
   bar, and property temperature curves exist for about ten substances.
   `properties/` takes JSON files that outrank the built-in table.
10. **Study types are one level deep.** `StudyResult` is flat, so an uncertainty
   study *over* a map cannot be asked. And `_calibrate` and `_design_point` are
   still one-at-a-time searches, the way `_optimise` was before it learned to
   contract its step; `_design_point` is a secant search that wants a monotonic
   response it does not check for.
11. **`schedule["output_every"]` is stored, shown and ignored.** The interview
   has a *Record every (s)* box, `Study.schedule` carries the value, and
   `g4compile` passes only `dt` to the solver — where `dt` is *both* the macro
   step and the recording interval (`g4system.System.run`). So the box does
   nothing, and the two cannot presently be set apart: asking for a finer plot
   also shortens every engine hold. Either wire it through or take the box off
   the page; leaving a control that does nothing is the worse of the three.
12. **Autofill does not fill in `vary`, or the "what I already have" step.**
   `vary` targets only exist after the resolve, so the draft notes it and the
   review step still asks. `Have` entries point at a file on disk, which is not
   something to guess at.

   **What autofill does not do** (track L, merged at stage 7's boundary; each line's evidence is in
   `C:/dev/llm_measurements/DOES_NOT_DO.txt`, under the same number):

   1. A quote is checked for being in the paragraph, not for supporting what it is attached to.
   2. Timed loads are placed only in the forms it reads ("trips off after 20 s", "on at 10 s and off at 30 s", their Turkish forms); any other stated time is named under "Needs your attention", and the load stays constant.
   3. `probe(x, y, z)` is never offered as a reduction.
   4. Stop closes the model's stream, and Ollama stops generating; whether an OpenAI-shaped server stops is not measured, and Stop does not reach a server's queue.
   5. Nothing is ever removed from a study: "remove the heat load" is named "Not applied" with its words.
   6. A study that has a kind keeps it; the draft says what the description was read as.
   7. A limit with no unit (10 of the catalogue's 16 criteria) is never confirmed by a quote; it stays the catalogue's default.
   8. A Turkish paragraph with no Turkish sign is read as English, so its "2.500 kW" is read as 2.5 kW.
   9. It never creates or chooses engines, couplings or wiring, never answers a field or a decision question, never fills `vary`, and never changes g4study, g4catalog or the resolver.
   10. "A second" is not read as a duration; Turkish rigor phrases are not read as an explicit rigor.
   11. What a person sees was checked for the first time on 4 October 2026 at 23:45, when the real window was driven and pictured: until then every check and every dry drive read the widget, not the screen - and the review pane had been covered since 12 September (mended at the merge). Only the drafting window's review pane is checked on a picture; the rest of the window's look is not.
   12. Since C3 (11 Oct 2026) the user's own limit is drafted onto Goal.limit from the paragraph's words; one it cannot read as a limit is named with why.
   13. The model stage may propose a model operation nobody asked for; it is staged, shown "not applied", and never applied without the person.
   14. A load whose quote holds two numbers in its unit takes the first; a method setting with two is not applied.
   15. After held-out 1, not mended: the timed forms it cannot read are named, not placed; "at its hottest point" does not choose between two goals on one quantity; model operations nobody asked for are still proposed.
   16. What the mends cost: body names are not translated (a Turkish "duvar" names no body "Wall", so its load is held and asked), and any unused number in a limit's unit blocks the catalogue's default.
   17. The mends after held-out 2 are not measured on unseen wording; the run length comes from the question's own clause, and switching words are a list, not an understanding.
   18. Where an engine already publishes a field on a mesh, a drafted goal on a scalar like temperature_max brings a 1-D method beside it instead of asking the field's maximum; the draft says so as "Apply adds this question" (observation for stage 7b).
   19. A number the model gives is kept only where a quote, or the paragraph, states it. That covers a method answer's value (in the question's unit; a bare number only for a quantity with none), a setting (in its own unit, or the quote's one bare number), a goal's moment, a word-backed pressure, and the sample count (only as "N samples"). One kind is not tied: a model operation's sizes, position, density and temperature. Those are staged, shown, and applied only by the person (roadmap, later work). Until 5 October the eval did not count a real quote stating another number, a goal's moment or an unstated sample count.

   On wording it has not seen, a draft still does something it must never do in about one sentence in five, so
   every draft opens with a banner: it is a draft, and each line is for the person to check.
13. **Small things.** Interfaces recompute on a fixed cadence when geometry
   moves, where event-driven would be better. `annealing` and `bond_damage`
   still have no `BlockDomain` entry - translation, not physics.

Two areas have evidence worth knowing before touching them.

14. **A study can see where a mesh field peaked and cannot ask.** The views
   show it; `Result.hottest`, `fraction_above` and `time_above` still refuse a
   mesh field (`g4system._on_a_line`), deliberately - that is roadmap stage 7.
   `g4viz.volume_above` already counts a mesh's cells by measure and is what
   `fraction_above` on a mesh should reuse rather than rewrite.

15. **A study of many runs has no pictures.** Everything above draws one run.
   A sweep, a sensitivity study, an uncertainty ensemble or a comparison is a
   tree of runs, and none of its outcomes is drawn - no response curve, no
   tornado chart, no distribution with its interval, no difference field
   between two runs. `DIVERGING` exists for the last of those and nothing uses
   it yet. This is the obvious next piece of the visual output.

16. **Smaller gaps in the drawing.** `Result.noise` - a Monte Carlo value's
   standard deviation - is recorded and not drawn; a trace from OpenMC has no
   band round it. Only tetrahedra are cut exactly; a hexahedral or wedge mesh
   falls back to the cells near the plane. A report of a large mesh is large:
   CalculiX's tube, 53,180 cells, gives 2.4 MB of HTML, because every visible
   facet is a polygon. The report is light-themed only.

17. **`examples/engines/pincell_study.json` fails in OpenMC on this machine.**
   The fuel reaches 1506 K and the nuclear-data library has U-235 at 1200 K and
   2500 K only, so OpenMC exits asking for `openmc.Settings.temperature` to say
   how a temperature between two is treated. Found by the visual-output sweep;
   it is a data and settings question in the OpenMC bridge, not a drawing one,
   and it was not changed.
18. **Three things a file can state that nothing checks yet** (Reviewer's
   review 10, on piece 2's merge; Gate placed them here, 8 October 2026):
   - a stated value that is no number ("value": "thirty") raises a bare
     ValueError at load, not a refusal by name - as before the ranges;
   - a mixture's own density of 0 is planned ready: density has no range in
     `g4props.RANGES`, being the body's own and not a material property;
   - a body's own `displacement_energy` (the setting `niel_dpa` falls back
     to) has no range; a stated one on a material or a method does.
19. **Undo of a face rename leaves an engine holding the new name**
   (Frontend's reading, 8 October 2026; Gate placed it here):
   `_carry_names` writes the new face name into the study's engine uses,
   outside the panel's Undo snapshot, so an Undo restores the body's face
   and leaves the engine use naming the face that is no longer there. To be
   mended as its own item.
20. **A saved run read back judges a goal whose limit follows its material by
   the catalogue's value** (Reviewer's review 12, N3; Gate placed it with
   M1c, 9 October 2026): `goal.material_limit` is set at compile and never
   saved, so 18's run read back judges its Structure against 1700 K, not the
   925 K it ran against. Nothing reads a goal off a saved run yet; M1c's plan
   line answers whether a run records the limit each goal was judged by
   (Gate's lean) or the recorded study is compiled again.
   **Closed by M1c (stage 7b, 10 October 2026):** a run records the limit
   each goal was judged by (`run.json` v2, `limits`), and a goal of a saved
   run is judged by it - 18's Structure against 925 K, as it ran; a v1
   record's goals are said as not judged.
21. **A mesh read back and changed inside one of its lists keeps its key**
   (M1b's review 14, the observation; Gate placed it here, 10 October 2026):
   a `g4wire.ReadMesh` drops its verdict key when an item is set, removed or
   replaced, and a mesh with its points item replaced is checked whole - but
   a point moved inside its own nested list is not seen, and a hit would
   hand back the verdict of the mesh as read. Nothing edits a read-back mesh
   in place today; M2's plan line answers it before any M2 code reads a mesh
   in place.
   **Held by a rule since M2 (stage 7b, 11 October 2026), still open:** no
   code reads a `ReadMesh` before `Mesh.from_dict` consumes it, which builds
   the immutable Mesh. `tests/readmesh_spy.py` watches every way of reading
   one; `tests/test_read_meshes.py` drives each reader on this side of the
   wire through it (an engine's answer, a command's from a real subprocess, a
   native run and its saved run read back), and the solver tier's replay
   (`replay_body_reads.py`) the workers' own, on every kept request. The
   structural close - the lists read back as tuples - was measured at M2's
   step 0 and rejected on its cost (Gate): at a million points the points'
   conversion costs 0.16-0.24 s against the key's 0.12-0.13 s, the cells'
   1.3-1.6 s, on top of `tolist()`'s 0.7-1.0 s
   (`stage7b_measurements/m2/step0/gap21_cost.json`). A later reader that
   needs the arrays before `from_dict` converts that mesh itself and says so.
22. **Two saved runs compared pay for both meshes' fingerprints** (Gate's
   observation on M1c's step 0, 10 October 2026): `g4runfile.compare` asks
   `Mesh.fingerprint()` of each run's mesh - 5.9 s of its first call at a
   million points, the subtraction itself 0.05 s. A mesh read back through
   `g4wire` carries M1b's verdict key, which could serve as the identity
   where both carry one. A later item.
23. **Track L's replay of recorded model answers is dead on main** (Gate's
   ruling on track L's C3, 11 October 2026): Track L's replay of recorded
   model answers (tests/eval_autofill.py --mode replay) has been dead on main
   for every set since 12c7c73 (M0b: the load mass_flow changed the
   conditions prompt's hash), and unseen until 11 October 2026 because a grep
   read a wrapped error as '0 misses'; the methods/settings passes of E09,
   T02, T06, T09 and of H03, H12, H15, H19, H20, H21, H22 have missed since
   before ec4f465, also unseen. C3 was measured with a lenient replay outside
   the repo (C:/dev/llm_measurements/c3/replay_lenient.py). The recordings
   need re-taking with model runs (Casper's cost, his word), or the harness a
   named lenient mode - a plan question for the next track L step.
24. **A Turkish paragraph naming its bodies in English drafts no second
   sentence's limit** (Gate's ruling on track L's C3, 11 October 2026):
   body_relevance reads a body's English name and notes only; a paragraph in
   Turkish with bodies named in English scores 0 on every sentence, so C3's
   second-sentence rule (Planner._paragraph_limits) never drafts for it - 1
   of the 10 limit paragraphs (H21). The sense words have EN + TR lists; body
   words have none. Whether a body's name may be matched by a word the
   model's own goal quoted for that body is the next track L step's plan
   question, not a word table.
25. **The published conjugate case disagrees with its paper, by name**
   (stage 7b, M2, 11 October 2026; ROADMAP's M2 record has the numbers):
   `tests/check_cht_published.py` reads every comparison as it falls, and
   three stand outside their tolerances with their measured non-causes. The
   plate's surface runs 0.010-0.06 below Fig. 8(a)'s k = 1 curve over most of
   x and 0.098 at the leading edge (the domain, the inlet, the fluid's and the
   solid's meshes each measured and none the cause; the paper's curve starts
   at 0.46 where the slab meets the stream, ours at its first face 0.0012 b
   in). Table 1's fluid alone sits 9-11 % above the paper's Re = 500 row in
   both columns; its Nu-bar/(Re Pr)^1/2 (1.133) sits on the Theoretical Pr -> 0
   value (1.128), its C_d Re^1/2 (1.642) does not (1.328) - M2's review 1, Z3,
   which found the first wording true of Nu only. And the balance's start-up windows (the
   first 10.6 s) are above 1e-4 as set. What would say more: the paper's own
   mesh and far-field top (y = 5 b with its formulas, ours a slip wall), a
   second published code on this case, or the authors' Table 1 at finer
   Pr. Not widened; not mended by choosing a mesh.

**Stage 7b's close (M6, 17 October 2026; Gate's rulings 24-29) - stage 8's
planner reads these first.** Each is decided, or carried to stage 8 by name
(`ROADMAP.md` stage 7b, M6's entry):
- Decided, two ways to ask a maximum: carried as stage 8's plan question.
  Today a scalar `temperature_max` beside an engine's published field brings
  a 1-D method; each answer says what it is. Should a scalar maximum be
  answered from the field first?
- Decided, the model's beam: a study's source is its engine use's.
  `SystemSpec.beam` is the spatial page's, read only by `build()`, and on in
  none of 53 study files. **Stage 8's first commit**: a compile refusal of a
  beam that is on.
- Decided, a dialog under a withdrawn window: the desktop window watch judges.
  A guard for a Toplevel mapped under a withdrawn master, and a test opening
  each named dialog under it, go with the next GUI milestone (Frontend's).
- The OpenFOAM cell reader, checked late against two adopted readers (C5):
  it agrees with both to float32's rounding and stays. Reading through either
  would add a .venv-vtk process after the participants end - VTK's reader
  5.1 / 0.8 s, foamToVTK and its read 0.35 + 1.8 / 0.05 + 0.24 s, fluid /
  solid, each by its own clock as `C:/dev/stage7b_measurements/m6/A/A_RESULT.md`
  records it (time.perf_counter around each read; date stamps around
  foamToVTK) - and bring float32 where the bridge reads doubles. That hop is
  stage 8's plan question.
- `series_for` as a keyed lookup (quantity, body, source): stage 8's, by
  name. 0 of 119 goal questions and 0 of 899 recorded signals need it today;
  stage 8 brings it when two producers answer one quantity in one body.
- The fold of `g4volmesh.extremes` into `g4meshfield.extreme`: the first
  stage-8 commit that touches `solve_meshfem`. On a tie the note will name
  the first node by mesh order and the tie's box, where it names the last
  tag today; `extremes` and its two tests go then, in the open.
- The hard lines (ruling 29): from the next line, the solver tier and the
  scenarios may run side by side, as m6/B ran them, or in series - the line's
  record names which. Identity is judged as before. A seconds figure enters a
  record only from a run alone. A row that fails or times out only side by
  side is run alone before it is read; if it recurs, it runs alone from then
  on.

**Stage 8, M2 - KRUSTY from the open papers, untuned (19 October 2026).**
Its numbers are in `ROADMAP.md` stage 8, M2's entry, and its records in
`C:\dev\stage8_measurements\m2\` (`M2_REPORT.md`). What the next piece has to
know:
- Two defects were LATENT IN MAIN, found by running `krusty_study.json` the
  way the app runs a saved study, and fixed failing first:
  - under the app's geometry, OpenMC was handed only the bodies an engine
    answered for, and the rest went at the builder's 1 g/cm3 stand-in
    density, since M1b (af48690). Now every body the connection gives matter
    is handed (`Adapter.bodies_handed`), and a cell with matter the request
    left out is refused by body;
  - a use's `where` was ignored by the compile for Analytic, Table, Command
    and Geant4, since the initial commit (28049d6). It is read by
    `EngineUse.regions` for every bridge now, and an empty `where` is refused
    in words.
- A body nothing moved is handed its stated mass and density as doubles
  (`g4compile._held`); what moved is mass over volume, as before.
- THE RULE (M2-14f): no seal says "equal as doubles" for an OpenMC k at 32
  threads. OpenMC 0.16.0 does not reproduce its own k as a double from one
  input (within 1.0e-13 relative). Seal the printed digits, or a bound stated
  before the run.
- M2-14's three test files were not run_all groups at a3b5d17, so the first
  whole line (out_a3b5d17) ran them only by hand. They are registered now, and
  `tests/test_run_all_groups.py` holds every `tests/test_*.py` to being a group
  (hardline_select's whole reads `run_all.CHECKS`, so it cannot see a file no
  group names). The whole line on that tip ran them.
- For Casper: whether `krusty_study.json` ships.
- Carried by name, none of them M2's to answer:
  - the pipes-follow rule (S4: -14.0 +/- 4.4 cents, over its sealed
    threshold);
  - the generator's summary print constant (17.34);
  - the 'thirteen' test name, and the fifth hard-coded count in
    test_model_beam;
  - a mother and its child: the app asks for the touching face, which the
    geometry states;
  - CommandAdapter is opaque: what the program builds is not visible to the
    app;
  - HEAT_INCLUDES_DOSE: a body inside `where` can carry both watts and Gy/s
    by surrogate. It is traced, not measured, and predates M2;
  - the solver settings read by `spec.solver.update(...)` share review 31's
    AH3 flaw (a setting of another shape is not refused by name);
  - the shim pan's place: no document places it;
  - M1c's face mean on a non-uniform field. S4's expansions were each at
    one temperature, so it is still not measured.
  - g4fmu's finalizer joins the pump thread it runs on (`Worker._release`,
    7b code since ee569dc): the fmu group passes and prints an ignored
    "cannot join current thread"; seen in 2 of 5 run_all logs; read, not
    measured.
  - a builder used outside a study's compile accepts a child crossing its
    mother's bore wall: `g4openmc_app.within` checks the mother's outer
    surface only (review 34; the compile's cut refuses it by name, so no
    study reaches the builder with it);
  - a cutter that moves: the live copy's cut is the one computed at sync,
    while the builder cuts by `geometry_at(t)`; no shipped study moves a
    cutter (review 35). Named for whoever first moves one, with a
    measurement then.

**Stage 8, M3 - KRUSTY's 15-cent free run on one clock (24 October 2026).**
Its numbers are in `ROADMAP.md`, in stage 8's M3 entry. Its records are in
`C:\dev\stage8_measurements\m3\` (`M3_REPORT.md`). What the next piece has to
know:
- **The run.** `examples/engines/krusty_free_run_study.json` runs the free run
  through `tests/run_krusty_free_run.py`, and `tests/read_krusty_free_run.py`
  judges the clock's arithmetic in the record (J0-J7). The physics is said,
  never judged.
  - R01 is the run of record. The seventeen runs are R01 and sixteen bounds,
    each R01 but one thing. All were run on c1c3c08 under the sealed
    statement and seal, and every one is FAIL 0.
  - Stage 9 opens on these parameters, frozen. Nothing was tuned, and nothing
    was read off the paper's figures. *(1 November 2026: stage 9 opened with
    M1, a live OpenMC on the clock; the comparison is its M2.)*
- **OpenMC answers before the run, by three files:**
  `krusty/kinetics_groups.json` (run 0), `krusty/heat_shape.json` and
  `krusty/reactivity_feedback_free_run.json`. M3-0 measured OpenMC on the
  clock out: one eigenvalue costs 2,587.8 s, the 720 steps 517.57 h against
  the sealed 8 hours. Casper's answer (25 October): stage 8 closes so, and a
  live OpenMC on the clock is stage 9's first named milestone, its cost
  probed first - the heating shape live every ~60 s, or k checked live at
  about six times in the run (`ROADMAP.md`).
- **The driver's memory, before stage 9's first run of record.**
  `run_krusty_free_run.py`'s driver keeps about 28 MB a call and about 8 GB
  more at its end: 24 GB each at 720 calls. Its cause is not read. Two runs at
  once need about 50 GB of commit on this machine.
  *(1 November 2026: mended at M1-1, `14f5635`; ROADMAP "Stage 9", M1.)*
- **A long run inside a Claude Code session needs**
  `CLAUDE_CODE_DISABLE_BG_SHELL_PRESSURE_REAP=1` in that session. Two attempts
  of one pair were stopped by the memory-pressure reaper, inferred and not
  measured (`M3_REPORT.md`).
- **The rows.** Four tier rows are M3's: `openmc_kinetics_groups` (M3-1),
  `meshfem_transient`, `follow_cut_fuel` and `one_clock_cut_fuel`.
  - `one_clock_cut_fuel`'s check pins its own region's T0 (294.0 K) since the
    shipped file's Fuel moved to 293.25 K (6937274).
  - Its record of record is unchanged. A rerun runs under its own statement,
    as the close line's did.
- **Count pins a new engine example moves.** CL1 is the close line's finding,
  mended in a7345bb:
  - `test_coupled_study` counts the `*study*.json` files;
  - `test_seeded_defaults` counts the position questions, two per body.

  Both moved with the free run's file and were found only by a whole run_all.
  A new engine example also moves `test_model_beam`'s and `test_go_back`'s
  counts; M3-6 moved those in its own commit (5123dc1).
- **A raise added is listed.** CL2 is the close line's finding on the
  mended tip cbc568f, mended in 8d62599. Review 37's AK5(1) added three
  raises on the model step's path, and `test_go_back`'s
  `ON_THE_MODEL_STEP` did not list them. Its pair ran its own test file
  but not test_go_back: G1-G5's lesson, below, still holds.
- **Review 37 (round 1).** The saved run's transient samples are one step
  early (the contract above). Mended failing first, each refused by name:
  a feedback block naming no body of the study, one body's loss on
  several bodies, the delayed constants out of their ranges, a loss face
  listed twice, a negative shape fraction. The kinetics table's bytes are
  pinned by a test.
- **G1-G5's lesson:** run test_go_back, test_native_engines, test_repeat,
  test_model_beam and test_engine_reads on every commit that adds a raise, a
  produced quantity, a by-body read, a shipped JSON or a body read.
- **For Casper:**
  - whether `krusty_free_run_study.json` ships;
  - the kept call folders and the stopped and failed attempts (QE);
  - the pagefile's reset.
- **Carried by name**, none of them M3's to answer. The whole list is in
  `M3_REPORT.md`, "Carries":
  - CalculiX's C3D4 heat step lumps capacity and film at one point. The
    cross-check builds g4fem that way.
  - The request's density is g/cm3. `check_free_expansion` still hands
    7850.0, unread by a static solve.
  - An interface silences an overlap (M3-5). It was measured, not raised.
  - The refusal admits an interface's name that a primitive's mesh never has.
    That is wider than the mesh, but never silent.
  - KRUSTY's sixteen pools and vapours and two MLIs are refused by the
    compiled study.
  - A conduction or contact domain on the MLI, beside an engine solving the
    fuel, would open a second path. It is a guard named, not built.
  - preCICE's linear-cell map is not bit-reproducible at the boundary. The
    shape of record is the two-process repeat's.
  - The schedule's `output_every` is read by no code of the run.
    `g4mapping.available()` says True when a backend was set.
  - Decay heat is not modelled. It is below the handbook's roughly 7 % of the
    peak, as said.
  - Recording a transient engine at the step's end, or comparing by the
    calls' times: stage 9's decision before its first run of record
    (review 37, AK1).
  - The kinetics table's use takes no sha256, while the block and the
    shape do; the saved run keeps neither the table's hash nor its groups.
    Its bytes are pinned by a test; the door is stage 9's (AK4).
  - `follow` is not in the one rule for a name: a misspelt body is refused
    late, at PointKinetics' first read, or not followed where nothing
    reads it. A carried state that kept the mesh's stamp but lost its
    temperatures restarts from the uniform start (AK5).
  - M2's carries are unchanged, except M1c's face mean, which is measured now:
    2.78 times the followed change at rmin.

### Real solvers, and what "verified" means here

`tests/check_geant4_transport.py` drives `g4engine.Geant4Adapter` against a
real Geant4 11.4, and through it `g4field.Geant4Field`.

All six bridges now have real verification: Cantera, CalculiX, pycalphad,
OpenMC, OpenFOAM and `meshfem`. What that means is that each drives its
solver and reports the answer without distorting it — never that a case is
a validated model of anything.

OpenMC has no Windows build at all: the Python API installs, the C++
transport executable does not exist for this platform. It runs here through
`runtime: "wsl"` in an `Ubuntu-24.04` distribution with conda-forge OpenMC
and a five-nuclide ENDF/B-VIII.0 library — H1, O16, U234, U235, U238, about
40 MB against the 2 GB a full library costs. Three checks:

- `tests/check_openmc_transport.py` — fixed source. Two of its five are
  physical bounds rather than comparisons against this app's own
  arithmetic: deposited power against injected power, and the flux against
  the uncollided flux computed from the same data library. A normalization
  error survives any amount of self-consistency; it does not survive those.
- `tests/check_openmc_depletion.py` — burnup and decay. The decay half has
  a closed form and is checked against arithmetic done here: a Cs-137
  sphere's activity at t=0 against λN from the mass and the half life
  (6.5e-7), then a pure exponential from the first step on (1.8e-15 over ten
  years). The burnup half has no closed form and is checked against a
  balance instead — the U-235 destroyed against the fissions the energy
  requires, which came out at a ratio of 1.205 against the ~1.17 that
  thermal capture alongside fission gives. Xe-135 saturates, Pu-239 breeds
  to 16% of the U-235 destroyed, and k_eff falls 175 pcm over five days.
- `tests/check_openmc_criticality.py` — eigenvalue, and the coefficient.
  **Godiva** (ICSBEP HEU-MET-FAST-001) comes back at `k_eff = 0.999435 ±
  0.000465` against the benchmark's `1.0000 ± 0.0010`, 57 pcm and half a
  combined sigma apart. That is the check on the absolute number.

  The **Doppler coefficient** is checked on an LEU pin cell instead, and
  the reason is worth keeping: Godiva's own coefficient measured +0.10 ±
  0.07 pcm/K, which is *correct* for a bare fast metal system and useless
  as a test, because zero is also what a broken measurement returns. The
  pin cell gives −1.897 ± 0.067 pcm/K, negative at 28 σ. Its absolute k is
  deliberately not checked — no cladding, no S(α,β) — but a difference
  between two runs sharing both omissions is still a coefficient.

That second check is **invariant 4 running end to end for the first time**.
`"coefficients": {"alpha_fuel": {"delta_temperature": 606.0}}` in the
connection makes the bridge run the eigenvalue twice and report
`alpha_fuel` as (1/k₀ − 1/k₁)/ΔT; `PointKinetics` reads that name off the
model and turns it into feedback the solver integrates at its own
resolution. Fed the pin cell's number it returns −1151 pcm at 900 K.

The name is the entire interface between them, with nothing in between to
catch a typo — a coefficient published under any other spelling is not an
error anywhere, it is never read, and the reactor runs with no Doppler
feedback while everything else looks healthy. There is a test comparing the
two ends.

Docker is still the better runtime where an image is available, because WSL
has **none of its isolation** — no read-only reference, no writable-output
rule, no disabled network. Its image pulls still die with `EOF` at
`production.cloudfront.docker.com` while PyPI, GitHub and the IAEA all
download at full speed, so that is the registry CDN rather than the network.

### "Describe it in words" is verified against one model, on one machine

*(Track L, merged at stage 7's boundary.)* The drafting window as it is now:
every draft opens with a banner saying it is a draft and each line is the
person's to check; a line Apply will not use says "not applied", with its
words; a goal Apply would add says "Apply adds this question"; and Stop
stops - it closes the model's stream, and Ollama stops generating. Its review
is made inside the pane it shows in, so it is on screen: until the merge it
had been covered since 12 September, a defect of main the real window found.
`tests/test_autofill_checks.py` holds what autofill may answer for the user
and what it must leave asked; `ROADMAP.md` "Side track L" has the measured
tables.

`qwen2.5:7b-instruct` under Ollama, three cases (vessel embrittlement,
radiolysis in a gamma cell, loss-of-flow heating), 7–10 s each, all
resolving and compiling. It picks `dbtt_shift` out of 101 quantities from
the word "embrittle" and `melt_fraction` from "near melting". Nothing else
has been tried — not a 3B, not a 70B, not LM Studio or llama.cpp, whose wire
shapes are covered only by the stub in `tests/test_autofill.py`.

Three defects came out of that first real run, and all three were mine, not
the model's. They are worth knowing because the same shapes will recur:

- **Few-shot examples leak.** The prompts' examples were nuclear, so the
  model returned the example's own goal and load nearly verbatim and the
  first run looked perfect for the wrong reason. Every example is now about
  a lamp filament and says so. **Never write an example in the domain you
  are testing on** — you cannot tell copying from understanding.
- **The gloss comes back attached.** Shown `Wall (tube) - Iron 70%`, it
  answered `"Wall (tube)"`. The names are quoted and repeated as a bare
  list now, and `_snap` strips a trailing gloss.
- **It cannot divide.** Asked for an interval giving 50–500 points over
  forty years it gave 10, then 14 600. That arithmetic is now done here and
  the model's answer kept only if it lands in the band.

What did *not* respond to prompting is arithmetic on exponents: it writes
1e11 for 1e14 while quoting the right words. Hence `stated_in_request` — the
`note` must quote the request, and where the quote is real *and* carries the
load's own unit, the quote wins and the correction is reported. Deliberately
narrow: "155 bar" against a load in Pa is a conversion the model may well
have right, so a unit mismatch means the check does nothing.

The prompts are the only parts of this feature tuned rather than derived.
Change them against a real model, not by reading them. The manual complex
exercise now uses a 16-region BWR-style system for scram, station blackout,
and lifetime requests; run `tests/manual_complex_autofill.py` with Qwen.

The evidence checks carry unit-conversion tables (`LOAD_UNITS`,
`PARAM_UNIT_GROUPS`), and two traps live there. A unit alias is compiled
into a regex, so a caret must stay *escaped and made optional* (`\^?`):
written as a bare anchor it matches nothing, and the check then **fails
open** — every alias containing one is dead and every invented value passes.
`tests/test_autofill.py` walks every alias against its own spelling for
exactly that reason. And the tables match case-insensitively, so `mn`, `ma`
and `mpa` each pick one of two meanings (mega- or milli-); the common
engineering reading was taken, and a description using the other converts by
1e6 or 1e9 without complaint.

---

## Speed, and what it cost

A run used to spend **93 per cent of its time building the numerical
Jacobian**, and about half of what was left deriving material properties it had
already derived. Two changes, together worth nine to thirteen times on the
molten-salt reactor:

- **`g4props` caches.** A property lookup is pure, and the solver asks for
  hundreds of thousands of them. Nothing quantises temperature: rounding it to
  a bin would be faster and would flatten the Jacobian, whose whole method is
  to move one state by 1e-7 of itself. What is cached is every answer that
  provably did not read a temperature curve, decided by watching a counter in
  `_interpolate` rather than by predicting which branch will be taken - the
  same "asked, never declared" rule as everywhere else. Exactly
  value-preserving: 59 048 samples against a cache-free path, no differences.
- **`ros2` reuses its Jacobian** for up to `jacobian_age` accepted steps, and
  drops it on any rejected step or failed factorisation. W is refactorised
  whenever *h* moves, because W is `I - h*gamma*J`; only J ages.

The second one is the only change in the app that trades accuracy for speed,
so it is worth knowing what the trade is. Against the twenty study files, 40
of 41 series in the worst case agree to within 0.007 per cent of their own
peak and the 41st to 0.25 per cent - inside the solver's own `rtol`. It
converges: tightening `rtol` from 1e-5 to 1e-6 shrinks the gap between an aged
Jacobian and a fresh one by two hundred times. And `jacobian_age = 0` restores
the old behaviour **bit for bit**, which is the check to run if an answer ever
looks like it turns on this.

Timings move a lot with how hot the machine is - the same benchmark read 18.8 s
cold and 35.4 s after six minutes of load - so compare configurations
back to back, never across sessions.

**Stage 1 moved the cost from the Jacobian to everything around it.** The
integrators run on NumPy arrays. A model whose domains all declare which states
each derivative can depend on gets a structured sparse Jacobian, its columns
coloured so that a 320-cell plate needs a handful of evaluations rather than
320, and factorised by LAPACK up to 64 states and by SuperLU above. The plate
went from 24.8 s to 0.60 s on the same 798 accepted and 5 rejected steps, within
9.4e-14 of the old answer, and 10,000 cells take 14.9 s. At that size the
profile says the next time sink is `CoupledModel.outputs`, not the solver.
Nothing in it trades accuracy: a wrong pattern fails the probe and costs time
(invariant 50). Stage 2's typed ports cost 1.7 % across all 27 studies,
measured side by side.

**Stage 5's backend costs time, measured back to back.** The cooled plate is
7 to 11 % slower (320 cells: 0.82 s to 0.88 s) on the same steps; the species
cases of `domain_snapshot.py` about 25 %; a current through a stack 1.8 times,
since a steady solve at every evaluation replaced summing ten resistances. The
operator itself is about 3 % of the plate's run. A steady solve below 64
unknowns is dense, as the integrators' are - building a sparse matrix for ten
cells cost more than solving it, and the first version, which also rebuilt the
operator at every evaluation, took three times as long.

---

## Traps that have bitten more than once

- **A study records its part's SHA-256, so a line ending is a changed part.**
  `g4cad.digest` hashes the file's bytes, and the makers write a STEP file
  with LF (`make_cad_parts`). A new part carried into the tree with CRLF is a
  different part: the study that records it says "its part file is not the one
  its faces were named on", and `make_studies` writes that digest into the
  example. It cost a hard line on 22 September 2026 - the run reported the
  examples and the parts "made again: DIFFER", which is the measurement doing
  its job. `.gitattributes` marks `*.step`, `*.stp` and `*.brep` `-text`, so a
  checkout keeps their bytes; anything that copies one must keep them too.
- **gmsh numbers a STEP file's entities per process, so the order parts are
  written in is part of their bytes.** `make_cad_parts` writes every part in
  one process; a part added after the others leaves their bytes - and every
  digest a study records of them - as they were, and one added before them
  changes their bytes. Stage 6b's `bar_part.step` and `holed_plate.step` were
  appended after the six, and the six stayed byte for byte.
- **A scan reads the input the way its consumer does.** Stage 6b's one rule
  for a name was scanned over the corpus's 420 names with the rule's own
  reader, found nothing, and could not have: that reader misread what the
  engine reads - a face as a body, an overridden setting as in effect (review
  8, B1). A zero from a scan is vacuous until a planted hit is found, and the
  planted hit is read by the consumer's reader.
- **A goal that names several bodies still has to answer with one number,
  and which one cannot be the order they were typed in.** `goal_value` returned
  `values[0]`. A wind farm whose second machine took the fatigue reported its
  first: 0.0135 against 0.108, eighty-seven per cent low, in seven of the
  fourteen study types. It read as correct whenever the first body happened to
  be the worst one, which is most of the time. It now reduces toward the goal's
  own limit - largest for a `max` criterion, smallest for a `min` one - and
  `goal_body` says which body it was. `crossing` had the same shape and now
  takes the earliest crossing rather than the first body listed that crosses.
- **A penalty added to a sentinel is not a penalty.** Ranking infeasible
  designs as `1e300 + missed` orders none of them: the violation lands below
  the last bit of that exponent, `1e300 + 2870 == 1e300`, and an optimiser
  given that walks nowhere. Rank with a tuple - `(0, value)` against
  `(1, missed)` - where the ordering is exact by construction.
- **A search with a fixed step is not a search.** `_optimise` moved by a
  quarter of each range and never contracted, so it could only ever land on
  five points per direction however many sweeps it ran. It now halves the step
  when a whole round finds nothing, down to a five-hundredth of the range.
- **Silent zeros.** The commonest failure mode by far: something reads a
  quantity nobody produces, gets `0.0`, and every other sign of life looks
  correct. Three separate bugs were this — a snapshot overwriting a live input,
  `model.input()` not seeing owned state, a global quantity asked for per body.
  When a coupling "does nothing", check the value is arriving before checking
  the physics.
- **Declared vs actual.** Any hand-written flag mirroring a fact will drift.
  It has now happened to the engine catalogue as well. `g4catalog.ENGINES` says
  what each external code can be asked for, and an adapter's `PRODUCES` says
  what it computes — two copies of one fact, and they had already parted
  company. The OpenFOAM bridge has read a mean gauge pressure since it was
  written, `examples/engines/openfoam.json` demonstrates exactly that, and no
  usage mode offered `pressure`, so no study could ask for it. The direction
  that matters is *adapter to catalogue*: an engine may offer a quantity before
  anything computes it — that is how breadth stays visible — but a quantity a
  bridge really computes and nothing offers is simply unreachable, the same
  shape as invariant 9 applied to outputs. `tests/test_native_engines.py`
  checks both directions now, the second only while no buildable method asks.
- **Dark-theme assumptions.** `parse_color` used to lighten dark colours and
  `shade` faded toward black. Both were backwards on paper.
- **Writing patch scripts through a shell heredoc mangles backslashes.** Write
  the patch to a file and run it, or use an editor. It has now done this seven
  times across three sessions — `"\n"` becoming a literal newline — most recently
  in a dialog whose help text was full of them. The file still *parses*,
  because a string literal may span lines, so it fails later and elsewhere.
  On 21 September a doubled `\\b` in a test's regex came out as a backspace:
  the regex matched nothing, and the test passed without testing anything.
  A test that loops over what it found should count what it checked.
- **A `>` passed through `wsl.exe` is the WSL shell's redirect.** On 21
  September `wsl -d Ubuntu-24.04 -- conda search "moab>=5.5"` wrote 1.2 MB of
  search output into the repo root, as a file named `=5.5`; `git status` caught
  it before a commit. Pin a version with `==`, or put the command in a script
  file and run that; and read `git status` before every commit.
- **A catalogue default is a statement.** Every door that makes a domain - the
  resolver, the chooser's answer, the method dialog, Add phenomenon - writes
  every catalogue default in, so a zero whose words say "takes the material's
  own", or a blank that says "this body", reaches the domain as a present
  value, and `self.p(key, fallback)` reads a present zero as zero. The first
  review of stage 6b found a stress of 0 Pa that way, and the scan behind it
  found the same in a dozen more methods: a fatigue with no swing, a crack
  with no wall, a schedule stopped at the first instant, an activation energy
  declared in kJ/mol and read in J/mol. Read such a number with
  `Domain.stated_or`, and give a "blank" a blank default;
  `tests/test_review_stage6b.py` holds the table and the list still to mend.
  And a study saved before a default changed keeps the old one, since stated
  is kept (stage 5d): one saved before `b7cc4f6` with a stress method a door
  made keeps `stress_free_temperature` 293.15 K, where the same study made
  today starts from the body's own temperature; one saved before `d36f2a3`
  with a door-made Norton creep keeps Q = 280, read in J/mol; one saved
  before M1b's first review was resolved with a PID, an on-off switch or a
  trip a door made keeps
  the seeded setpoint 0.0 or limit 1.0 - a controller holding its body at 0 K,
  a trip at 1 K. No shipped or example file carries any of these; a person's
  own file might.
- **OpenMC's last bits move from run to run.** It is not bit-reproducible:
  study 28's k differs at 1e-14 relative between two runs of one tree, and
  `openmc_profile`'s re-celling residual prints 0 W or 1.78e-15 W with nothing
  changed. Comparing two solver logs, read that residual as "below 1e-12 W"
  (Gate, 21 September 2026) - in the comparison, never in the check, which
  prints what it measured - and a k within that spread as the same.
- **A NaN passes every bounds check.** Every comparison against NaN is False,
  so `low <= v <= high` says nothing and the value is reported as fine. Test
  `v != v` first. A claimed group with nothing writing its port produced
  exactly this, in a scenario that otherwise looked healthy.
- **A singular rate at t = 0 destroys the step size.** The bare parabolic law
  `dx/dt = kp/2x` and the square-root ageing law `df/dt = B^2/2f` are both
  infinite at zero, and an implicit solver answers by taking microsecond steps
  for the whole run. Both now carry a finite surface-reaction term in series -
  Deal-Grove for the oxide - which is faster *and* more correct.
- **A hard switch in a derivative is worse than a stiff one.** Ablation
  switching on at a temperature made the reentry case run past ten minutes
  without finishing; smoothed over a 50 K band it takes 0.7 seconds. The gate
  in `MitchellSchaeffer` is smoothed for the same reason.
- **A domain that contributes to a source and then reads it reads its own
  contribution.** `AblationSEB` subtracts its heat sink from `heat_source` and
  reads `heat_source` to size that sink - which by the derivatives pass is the
  *net*, cutting the recession by two orders of magnitude while the published
  value stayed right. It now records what it removed and adds it back.
- **A wrapped block's units are its own.** `swelling` reports per cent and
  megapascals into catalog quantities defined as a fraction and pascals, so
  `swelling_limit` at 0.05 would have tripped a hundred times early.
  `OUTPUT_SCALE` on `BlockDomain` is where that conversion belongs; a
  translation layer that does not translate units is not one.
- **A wrapped block's defaults are its own too.** `thermal_bar` defaults its
  right face to `fixed`, and fixed to an unstated temperature is fixed to
  absolute zero. An unstated face is now insulated.
- **A cache keyed on temperature is a trap, not an optimisation.** Property
  lookups are cached, and it is tempting to widen the cache by rounding the
  temperature to a bin. The Jacobian perturbs a state by 1e-7 of itself, which
  lands inside any bin worth having, so `d(property)/dT` would come back as
  exactly zero and the solver would quietly lose the coupling it is there to
  find. The answer would still look reasonable. Cache what does not read the
  temperature at all, and let the rest recompute.
- **Anything rebuilt per substep costs more than the physics.** `motion_env`
  was reconstructing the whole signal vocabulary on every call, and was four
  fifths of the run time of a reactor with a moving rod.
- **A source narrower than the solver's step is not there.** A 100 ms pulse on
  a 2 s clock is stepped straight over and nothing happens at all. Widen the
  source or shorten the step; the schedule method says so, and it was still
  worth finding out the hard way.
- **A capability's `provides` is looser than a method's.** Recording what a
  backend produces on the *capability* made every creep method look like a
  provider of creep **life**, so a goal asking how much life was left resolved
  to the strain law — which cannot compute it. It compiled cleanly and the port
  simply did not exist. `providers_of` now prefers method-level truth where the
  backends have given it, and calls `_ensure_registered` so the answer does not
  depend on import order.
- **A wrapped block reads every port it declares, not just the mapped ones.**
  `BlockDomain._inputs` supplied only what the map named, so `diffusion1d`
  raised a `KeyError` on its unmapped `source` port. It now seeds from the
  block's own input defaults first.
- **Borrowing methods by assignment does not borrow what they need.**
  `ReliabilityDegradation` copied three functions off `ReliabilityConstant`
  without inheriting from it, and one of them reached for a class constant that
  had not been copied — only when `activation_energy` was set, so nothing
  noticed. Subclass instead.
- **JSON has lists and no tuples.** A schedule written as `(t, value)` pairs
  comes back as two-element lists. Everything unpacks either, so compare values
  rather than containers — or a round-trip check fails on the storage format.
- **A GUI widget is not tested by importing it.** Everything in
  `tests/test_gui_path.py` and the reaction-editor checks drives the real
  Tkinter widgets on a withdrawn root: build the dialog, type into the field,
  read the value back. That is the only way the discarded-parameter bug would
  have been caught, because every part of it worked in isolation.

---

## History

What follows is how the app got here under the plan before the current one. The
numbers in it are real and still true; the stage numbering is the old roadmap's,
not `ROADMAP.md`'s, and nothing in it is a plan.

### The old roadmap's eight stages

The old `MULTIPHYSICS_ROADMAP.md` was the plan this was built against: stages
with observable completion conditions. It was written from inspection rather
than from re-running anything, so its findings were claims to verify - two of
the first stage's did hold up exactly, and checking them is what produced the
numbers below.

**Stage 1, repair physical ambiguities — done.** Its completion condition was
that non-unit-area and changing-profile examples cannot silently report
incorrect units or convergence.

| | |
|---|---|
| heat-flow units | `heat_flux` is now the face power divided by the face area, with `face_power` published beside it. Checked on a 0.27 m2 slab where the old code was out by 3.7x (invariant 32) |
| temperature reductions | A profiled body answers a scalar question by a named reduction, `mean` by default, and publishes its whole profile as a field (invariant 32) |
| profile geometry | An OpenMC profile tally must be one regular mesh filter dividing exactly one axis; an energy filter flattens to the same shape and would be read as a power shape |
| fields in residuals | Picard and the implicit step both measure and relax cell values, so a profile that reverses end to end is no longer converged (invariant 29) |
| catalog and docs | `reduction` is a catalog choice, so it is settable from the app rather than only from a script. The stack's own description and its applicability rule were reconciled last: both still said radial geometry and automatic contacts were unsupported, and the rule *hid the method entirely* from any body touching another - so a working capability was unreachable from the interview for exactly the geometry it was built for |

**Stage 2, complete spatial 1D coupling — done.** Its completion
condition was a cylindrical pellet conserving energy and converging to an
independent reference under refinement, which it now does: second-order
convergence to the analytical profile for planar, cylindrical and spherical
bodies, and an energy balance exact to 1e-12 at any state and mesh (see
SCIENTIFIC_VALIDATION.md for the table).

| | |
|---|---|
| radial geometry | A tube is solved as cylindrical shells and a sphere as spherical ones, taken from the body itself. Exact shell conductances, not area-over-distance, so a coarse mesh is already right about the shape |
| local properties | `k_of_T` and `cp_of_T` are each evaluated at every cell's own temperature - conductivity against the Kirchhoff transform, specific heat against the enthalpy integral to 1e-3 K over a 118 K rise. A constant `cp` gets the *pace* of a transient wrong even where the steady answer is right |
| volumetric heating | Power is spread by cell volume, not per node. Identical for a slab; for a pellet, per-node shares would cook the centreline cell |
| field histories | `Result.fields` keeps every profile at every step, with `hottest`, `fraction_above` and `time_above` - where, how much, how long |
| face contacts | A contact attaches to a face, resolved from geometry for nested bodies and stated otherwise. Series resistance with an optional gap conductance, checked against the fuel-rod formula |
| domains to fields | The stack publishes its profile and consumes a heating distribution. An engine reaches a domain through a *surrogate* rather than a wire (invariant 4), and a surrogate carries a scalar - so `CoupledModel.field_for_port` asks the engine that produced the number for the shape behind it. Following wires alone found nothing, silently, because there were none to follow |

**Face contacts are in too**, which completes the stage. A contact attaches to
a face rather than to a body, because heat crossing into the wrong end of a
profile enters at the far side and has the whole thickness to cross. Nested
bodies resolve their own faces - two shells meet where one's outer radius is
the other's inner one - and anything else must say `contact_face`, since a
box's equivalent slab has no orientation in the model.
`CoupledModel._check_stack_contacts` now refuses only what it genuinely cannot
answer, and says which parameter answers it. Resistances are series: half-cell
to each surface, plus `gap_conductance` if stated. Checked against the
fuel-rod formula - pellet, gap and clad - to 1.16 K on a 680 K rise.

**Stage 3, geometry and meshes — begun.** `g4volmesh` meshes a body straight
from the geometry that already describes it and names its boundary faces from
where they are, so a spatial solve no longer needs a second geometry kept in
step by hand. A pin-cell pellet meshed, solved and compared against the
analytical profile converges to 8 K on a 526 K rise, with the meshed volume
matching the geometry's own to 1e-9.

The backend question the roadmap raises was settled by taking the cheapest
route that works: **gmsh** for meshing (pip, brings its own binaries) and
**CalculiX** for the solve, because it is already installed, already bridged
and already verified, and it does conduction. DOLFINx would mean PETSc and MPI
and preCICE a C++ coupling layer; neither earns its cost until the problems
are harder than one body at a time. That choice is reversible - the deck
writer is thirty lines and the mesh is generic.

**The join is in**: `g4volmesh.to_field` reduces a meshed field onto cells
along a stated direction, and a `Field` now carries what that needs - each
cell's own measure, which direction it runs, and whose body it is. Reducing a
tetrahedral cloud onto a line is a modelling choice, not a conversion, so the
direction is stated: the same mesh binned along `r` and along `z` gives two
different, both correct, answers, and two fields that disagree about their
direction are refused where they meet.

Measures fixed a real error rather than adding a feature. A local quantity was
averaged by *length*, so a pellet's mean temperature under-weighted the outer
cells holding most of its material - 1278.98 K where the volume-weighted
answer is 1159.32 K. A field without measures keeps the old behaviour, so the
normalised line stays a supported special case.

**It is reachable from a study too.** The `meshfem` bridge has no case to
supply - it meshes the body out of the request's geometry, names the boundary
faces and writes the deck - so a study selects it like any other engine and
`examples/engines/meshfem_study.json` runs it. That makes the strongest check
in the repository possible: the same pellet solved by 1-D radial shells and by
3-D tetrahedra, sharing no code, agreeing to 1.83% of the rise and each within
a few per cent of the closed form.

**Stage 3 is complete.** The engine dialog offers a box per face of each body
it covers, filled from `g4volmesh.face_names`, which works out the faces from
the shape alone - so the editor needs no mesher installed and offers the names
the solver will really use rather than asking anyone to remember them. A face
left blank is insulated, which is the solver's own default and is said on the
page, because "nothing" and "held at zero kelvin" look identical in an empty
box and are not the same boundary condition.

The nodal field is kept rather than reduced away. A solve answers the coupling
with one profile along one direction, which is what a coupling can carry, and
that is a summary of what was computed: a peak between two of the profile's
cells is a peak the profile cannot report. So the temperature at every node,
and the mesh under it, is written beside the deck as `<body>_temperature.vtk`
- legacy ASCII VTK, no library on this side, opens in ParaView - and the log
records the true nodal range and where the peak sits in metres. A node the
solver did not report is written NaN, not zero, since zero reads as very cold
rather than as absent.

**The supported scope, stated so it is not inferred:** primitive bodies (box,
tube, sphere) meshed with linear tetrahedra, steady conduction, one
conductivity per body, faces either held at a temperature or insulated.
Quadratic elements are refused outright rather than shipped: gmsh's ten-node
ordering is not CalculiX's, and the elements it wrote came back as a nonpositive
jacobian determinant rather than as a better answer. Transient, contact between meshed bodies, and
anything but conduction are not in this path - the 1-D stack is.

**Stage 4, one complete spatial engine pairing - done.** A connection may
name a body's transport cells in order; temperatures are written into them
from the incoming profile and the same cells are the tally bins, so power out
and temperature in are the same partition by construction. Holding eight
slices at 600 K then 1500 K moves k by -1901 pcm at 20.3 sigma, which is what
says the path is real. The loop closes in five Picard sweeps at a tolerance
set above the Monte Carlo noise - it has to be, since a transport answer
varies by its own uncertainty between identical calls.

Running it for real found two silent defects that no unit test had: an axial
power profile being remapped onto radial shells (same cell count, so it
worked and was wrong), and the coupling's relaxation rebuilding a field
without its measures or direction. `Field.axis` existed for the first; nothing
was checking it where fields are consumed. Both now are, with regressions in
`tests/test_fields.py`.

**Stage 5, stateful strong coupling - done.** `checkpoint`, `restore` and
`commit` replace the flat refusal to iterate a state-carrying engine: it is
put back to where the step found it between sweeps, so a thrown-away sweep
leaves no trace in the inventory, the shared composition, the step counter or
the fitted surrogate. A decaying inventory swept about nine times per step and
landed on `N0 exp(-lambda t)` to the last bit at four step sizes; remove the
checkpoint and the same model does not converge at all, ending 8.1e3 below the
right answer. `Result.restart` carries the state vector, the held responses,
the inventories and the compositions, packed so tuple keys and fields survive
JSON exactly - stopping at 10 s and resuming to 20 s is bit-identical to never
stopping. A block that knows where its state is answers `state_time()`, and an
engine that advanced twice and reported once is caught by name rather than
absorbed. And a burned composition stops being private: `System.materials`
publishes it with its time and its author, one owner per body, claimed before
the run.

**Stage 6, cooling and mechanical feedback - its completion condition is met.**
A free body whose temperature varies through it is now stressed by that
variation: `thermal_stress.gradient_1d` integrates the profile into the
self-equilibrating stress, in the closed forms for a slab, a cylinder and a
sphere, matching the exact answer for a parabolic profile to 0.02% at forty
cells and converging at second order. A contact can be given a *width* instead
of a conductance, and then the gap narrows as the metal grows into it - a
pellet at 400 W runs 235.5 K cooler than the same pellet against a conductance
frozen at its cold value (re-made 3 December 2026; written 220 K while
Fuel|Clad was conducted twice, core finding F-1). And a stream now drives the
wall's own convective face rather than removing heat from its mean by volume,
with the fluid
temperature defined as the one that makes the wall's loss and the stream's gain
equal identically: the residual sits at 1e-16 across the whole range of flow
and film. And a reaction now runs at each cell's own temperature rather than
the body's mean, which for an Arrhenius rate is not a refinement: over a 600 K
spread at Ea = 150 kJ/mol the body reacts 190 times faster than its mean
temperature says, and by Jensen's inequality a lumped model of a body with a
gradient under-reacts wherever the rate is convex in temperature - below
`Ea/2R`, where every solid in a reactor is. Above it the inequality turns over
and a spread makes a body react *slower* than its mean says, which is why
`rate_ratio` is reported as it comes out rather than clipped to one.
Reaction enthalpy did not exist at all before -
`dH=` on a step states it now, and the local method puts the heat in the cell
that released it, which is the runaway a lumped model cannot see.

That work found two defects in what was already there. The convective boundary
treated the outermost cell centre as the surface, leaving out the half-cell
conduction resistance the held boundary beside it had always included - 27 K on
a ten-cell plate carrying 4 kW, and indistinguishable from a converged answer.
And there was no way to read a wetted surface temperature: the nearest number
was `temperature_back`, which is the last cell centre and is not it.

A review of the result then found seven more, all fixed and pinned in
`tests/test_review_stage6.py`, and four capability boundaries. Three of those
four were the review's own items D and E, and they are now built rather than
declared.

*Composition inside a body.* `species_field.cell_inventory` holds an amount per
species per **cell**, on the mesh the heat method already made, and the body's
total is a sum over it rather than a second state.
`chemistry.cell_kinetics` gives each cell one reaction extent from its own
concentrations and its own temperature, used for both the stoichiometry and the
heat - so a hot cell exhausts itself and stops, which no body-wide inventory
can do. `species_field.transport_1d` moves material as fluxes across faces,
each evaluated once and applied equal and opposite: diffusion first, then
upwind advection at a stated velocity, with closed, stated-concentration or
stated-flux surfaces. And `material_state.local_mixture` lets conductivity and
heat capacity follow what each cell now holds, which closes the loop back onto
the temperature that drove the reaction in the first place.

The two ends of the range are what makes it checkable. With no transport a test
body stops with 43% of its reactant still sitting in cells too cold to use it;
raising the diffusivity walks monotonically back onto the number
`chemistry.local_kinetics` gives, to 0.1% - a model that could not reproduce
the old one in the old one's own regime would be a different model rather than
a more general one. A cosine decays at the analytic `D(pi/L)^2`, second order
in the mesh; consumed and produced agree to 2e-16; a stated boundary flux
delivers what it says to eleven figures.

*Contact past first touch.* `contact.elastic_1d` turns the free-expansion
overlap the gap already computes into the pressure that makes the two bodies
fit - the interference-fit closed form, matched to an independent evaluation to
twelve figures - adds its Lame traction to both stress fields with its sign,
and conducts through the asperities by Cooper-Mikic-Yovanovich in parallel with
the gas. `gap_closed` reading 1 and a pressure appearing are the same instant,
because both come from one number.

What is left of the fourth boundary is that `rate_ratio` measures the
temperature spread and nothing else. `composition_spread` is the number that
says how far from well mixed a body actually is, and unlike a rate ratio it is
made of the composition itself.

And then all of it in one body, because each piece was checked on its own and
that is how a defect is found rather than how a model is qualified: 9 kW into
a plate cooled by a stream, with 40% ethanol decomposing exothermically cell by
cell, diffusing between cells, changing the conductivity from 15 to 34.5
W/m/K as it goes, and stressed by the profile it is left with. The interface
residual is still 0.0 W, the species accounting still closes to 8.9e-16 mol,
and the whole state - temperature, composition in every cell, properties and
stress - restarts from a saved record to 1e-6 of itself. An identity does not
stop being one because something else is running beside it, but nothing
establishes that except running them together.

**Stage 7 is done for the family the roadmap named.** Until now the app could produce
a number and could not say what the number was worth: a ten-cell wall and a
forty-cell wall both report a peak temperature to seven figures, and nothing
said which of those figures was the physics. The `converge` study type runs the
same study at several resolutions and reads the *differences* - `g4qualify`
measures the order the scheme actually achieved, extrapolates to zero mesh size
and quotes Roache's GCI band around what is left.

Each `vary` entry naming one of the app's own discretisation settings is a
ladder, and the ladders are refined **one at a time from the study's own
settings**: three knobs of three levels is nine runs rather than twenty-seven,
and the separate bands are what say *which* knob is still costing accuracy,
which is the number a user acts on. The corrections then add, which is exactly
true while the errors are separable - so every ladder has to contain the level
the study itself runs at, and one that does not is refused rather than silently
reporting for a different model. A setting that is not a discretisation is
refused too: refining a power is a parameter sweep wearing a convergence
study's clothes, and its "observed order" would be a number with no meaning
that a reader would nonetheless read.

The evidence is `tests/check_qualified.py`, against two closed forms the app
never sees. A cooled plate at its written twenty cells sits 0.129 K from the
hand solve; the extrapolation puts it 0.014 K away, inside a quoted band of
0.102 K. A pellet solved as radial shells goes from 2.08 K off to 0.02 K off, a
factor of ninety-three. And the band is checked for honesty rather than
accuracy: four different baselines, and the band each one quotes has to contain
that baseline's real error every time, because a band that holds three times in
four would be believed on the fourth.

Two results from that work are worth keeping in mind. `temperature_max`
converges at **first** order however good the field is, because it reads the
hottest cell *centre* and a centre is half a cell from the face where the peak
of an insulated slab actually is - so an order below formal is a real property
of an observable and is reported as one, while an order *above* formal is noise
in the differences and is refused. And the four error sources - discretisation,
Monte Carlo noise, uncertain inputs, omitted physics - are kept apart rather
than summed, because a study whose mesh band is 0.01% and whose material data
is 20% is not made better by a finer mesh, and one number would not say so.

*The other three things a number is worth.* The mesh band is the one this app
can shrink by working harder, and it is routinely the smallest of them. A
distribution declared on an input is sampled rather than refined, at the
study's own settings so the two do not mix: on the cooled plate a ten per cent
uncertainty in the film coefficient - which is what a convection correlation
actually is - moves the peak 13.9 K against the mesh's 0.10 K, and the report
says *parametric dominates* rather than adding them into one number that would
have said nothing. An engine's own Monte Carlo spread is the third and is
carried under the same `quantity@region` name the value has. The fourth,
omitted physics, has no magnitude and is never given one - it is the list of
assumptions, and six of them travel out of the coupled workflow.

*And whether it is a number at all.* `Result.balances` collects every quantity
the catalog marks a conservation residual and reports the worst; `Estimate`
carries them beside the bands, because an answer converged to six figures whose
interface balance is open is converged onto the wrong thing. `check_restart`
runs the study whole and again in two halves through a JSON restart record and
compares the goals - what that catches is state living somewhere the record
does not reach, which gives an answer right every time you run it start to
finish and wrong the first time somebody does not. And each level is *timed*,
so the fitted exponent prices one more halving: on the coupled body, 873 s at
forty cells growing as h^-1.68, so the next step costs 2790 s. That is half the
decision and a convergence table says nothing about it.

*The workflow, qualified rather than demonstrated.* Section 5 of
`tests/check_qualified.py` takes the heated, cooled, reacting, transporting,
deforming wall stage 6 built and refines it three ways at once: mesh order 2.33
against a formal 2 with a 0.01% band, the macro step and the coupling tolerance
both resolved, the conservation residual at 4.5e-16, the restart agreeing to
6.1e-14, and six assumptions carried out with the number - including that
density, stiffness and expansion still do not follow composition, so the stress
beside it is a constant-property solution.

Two defects in this machinery were found by running it rather than by reading
it, and both are pinned. A ladder whose levels agreed to inside the
integrator's tolerance was reported as **diverging** - "refining moved it
further, not less" - about a knob that had simply finished; a ladder carries a
floor now, and below it offers no order at all rather than a wrong one. And the
coupled body refined from five cells reported an observed order of 3.2 on a
second-order scheme, which no scheme does: the app refused the band, and what it
had detected was the five-cell answer sitting 8.9 K out while ten to twenty
moves 1.0 K. The ladder starts at ten because of that measurement, not because
ten looked nicer.

*Conservation, as a contract rather than a set of local identities.*
`conservation.ledger` owns one state per body - the net power crossing its
boundary, integrated by the same solver over the same accepted steps, with the
same rejections and rewinds - and compares it against what the body is
*holding*, computed from the state. That last word is the design: computing it
from the derivative instead makes the whole thing an identity, because
`sum(C dT/dt)` is exactly what the heat block divides by to get that
derivative, and it would report zero however badly the run integrated. Loosen
the integrator by eight decades and the residual grows by three while the
answer does not move at all, which is the sentence it exists to be able to say.

Atoms get the same treatment on a quantity that cannot be created: for each
element the total in a closed body is invariant whatever the network does, so
any drift is the integrator, the positivity handling, or a stoichiometry that
does not balance. The third is separated from the other two at compile time -
`Ethanol -> P` is named as destroying 2 C, 6 H and 1 O per event, and the
species half is declined rather than reporting a network as a lost run. Three
reasons can decline it and the ledger says which one applies, because a reader
offered all three reads none of them.

It found two defects in its own machinery on the first run. The Simpson
quadrature behind `stored` was written with an odd number of *intervals* -
Simpson is derived on pairs - and was 0.8% wrong on a capacity it should have
integrated exactly, which is small enough to read as physics. And a bare
`except` around a species lookup was turning a `NameError` from a missing
import into "this species has no elements", a statement about the chemistry
that was a statement about the source file.

*Correlated inputs.* Two properties out of one fit move together, and drawing
them apart understates the spread where they reinforce. A `vary` entry states a
rank correlation now - from the app as well as from a file - and Iman-Conover
induces it by reordering the draws rather than changing them, so every marginal
comes out exactly as declared and only the pairing moves. Correlations that
cannot all hold at once are named as such rather than quietly falling back to
independence.

*And the sweep over the shipped set.* `tests/check_qualified_studies.py` opens
all 27 study files, cuts each clock to a dozen macro steps, finds whatever
discretisation settings each one has, and refines them. Where a ladder comes
back with an order no scheme could achieve - the coarsest rung outside the
range an extrapolation assumes - it closes the ladder up and asks again, which
is what a person would do with the same finding.

It checks three of stage 7's four clauses per file rather than one, because
checking only convergence was checking the clause that happened to be easy.
All 27 are resolved on the settings they ship with, all 27 carry stated
assumptions out with their number, all 27 give the same answer after being
stopped halfway and continued, and every conservation residual any of them
reported closed. The assumptions column immediately found two more workflows -
the proton therapy plan and the cardiac model - whose methods had excellent
limits written in their docstrings and said *nothing* to whoever read the
answer. A survival fraction and a conduction velocity are exactly the numbers
somebody acts on, and both arrived bare. They say now.

That sweep immediately found something every other check had missed: two
shipped study files had a goal on bare `moles`, and a body holding three
species publishes `moles.Water`, `moles.Ethanol` and `moles.Calcium` and
nothing called `moles`. Every study type that reduces a goal to a figure had
been producing silence for them, and silence is indistinguishable from "the
limit was never reached". `test_study_files.py` passed them for months because
it asked whether *something* moved. The compiler refuses such a goal now,
naming the species that are there.

**The fourth clause: benchmark evidence, made rather than found.** Stage 7 asks
each advertised workflow for documented assumptions, benchmark evidence,
numerical convergence and reproducible results. Three are measured per file
across all 27. The fourth looked like a data problem - a bioreactor has no
closed form, so a reference has to come from outside - and that reading was
half right. It is right about *validation*, whether the equations describe the
world. It is wrong about *verification*, whether the code solves the equations
it claims to, because for that a benchmark can be **manufactured** for any
solver whatever its geometry.

`tests/check_manufactured.py` does that. Choose a temperature field - any
field, it need not be physical, only smooth - substitute it into the governing
equation, and read off the source that would have produced it. Feed the code
that source and the answer must be the field you chose, to a discretisation
error that then has to fall at the scheme's formal order. Nothing is fitted and
the exact answer is known in advance, so this measures what the error *is*
rather than estimating what it probably is.

    chosen:     T(x) = T0 + A cos(pi x / L)      insulated at both ends
    therefore:  q(x) = k A (pi/L)^2 cos(pi x/L)  and it nets to zero

Three geometries, because the Laplacian is a different operator in each and a
scheme quietly assuming a slab would be found out: **order 1.997 planar, 1.994
cylindrical, 2.001 spherical**, measured against the exact answer. And in time,
where the source varies and the field is uniform so the space discretisation is
exact - which comes back at order **1**, not 2, and that is the right answer to
the question actually being asked. The source arrives from an engine, an
engine's response is *held* between macro steps, and a staircase approximating
a decaying exponential is first order however good the integrator underneath
is. The app warns about that in every coupled run's messages; this is the
warning measured.

The fifth check closes the loop on `g4qualify` itself. It quotes a band without
ever knowing the true error - here the true error is known, so the band can be
held against it. The finest run sits 0.0308 K from the manufactured answer, the
band it quotes is 0.0385 K and contains it at 1.2x rather than vacuously, and
the extrapolation lands **5.1e-5 K** away - six hundred times closer than the
run it was built from.

Building it found a defect of exactly the kind stage 1 was about. `heat_source`
is in watts, an *amount*, so a distribution of it is the watts in each cell and
its scalar is their sum. Shaped as a *local* value instead, its scalar is the
cells' mean in W/m3 - and that arrived on a port meaning watts, with nothing
objecting. A body that should have reached 460 K reached 10578. The catalog
declares which quantities are amounts now and a field whose kind contradicts
its quantity is refused in both directions.

**What is still validation and not verification.** None of this compares a
study against an experiment. A manufactured solution says the equations are
solved correctly; whether those equations describe a fuel pellet is a different
question that needs a measurement, and thirteen checks in `tests/` are the only
place the app touches it - Godiva against HEU-MET-FAST-001, Couette against its
exact solution, pycalphad against SGTE unary melting points, closed forms for
the rest. They cover the engines and the reduced models, not a fed-batch
bioreactor. Writing a reference for that here would be inventing data rather
than validating against it.

Two meshing limits are recorded rather than hidden: only box, tube and sphere
are meshed, and only linear tetrahedra are written (second-order ones were
tried and CalculiX rejected them as inverted, because gmsh's ten-node ordering
is not CalculiX's). And a parametric spread describes the sampled outputs; it
is not a confidence interval, and a single hypercube does not establish its own
sampling error.


**Stage 8: the pairings the roadmap marked Next.** The roadmap ended at stage
7, but its own pairing table had already said what came after it: two
couplings marked *Next*. Stage 8 is those two.

*Electrical conduction with heat - done.* `joule_heating.resistive` gave a body
one resistance and so one current density, and its own limits named what that
could not see: a hot spot, which is where nearly every Joule heating failure
starts. `joule_heating.spatial_1d` solves the current on the heat method's own
cells, each at its own temperature, in the two orientations that differ
physically - *along* the conductor, cells in parallel, where the current avoids
a hot metal core; and *through* it, cells in series, where the heat goes where
it is already hot - and under the two drives that differ in stability. A stated
current makes a metal dissipate more as it warms and gives it a critical
current; a stated voltage makes it dissipate less and it always settles.

The feedback is checked against closed forms because a feedback checked only
against itself has not been checked. A thin copper strap lands on
`theta = I^2 R0 / (h A - alpha I^2 R0)` to within its Biot number - 0.016% at
half the critical current, 0.028% at four-fifths, where the feedback is most of
the answer - and settles to 0.01% of the voltage-drive quadratic. A constant-
resistivity busbar is exact to the last bit, because for a uniform source this
finite-volume scheme puts each cell on the continuum parabola identically. And
through a resistive ceramic with a real gradient it runs **16.7 K hotter** than
one resistance at the mean temperature, which is the hot spot, measured.

Running it past the critical current found that the integrator followed the
runaway faithfully to 4e30 K, which is not an answer about copper. It stops now
at twenty times the reference resistivity - several thousand kelvin past any
metal's melting point - with the sentence that is true: thermal runaway, past
where the linear law describes a metal, and drive it by voltage if you want it
to settle. And `g4elec` had never imported the app's own `SystemError`, so its
refusals were Python's builtin of the same name; the compiler caught those too,
which is why nothing had noticed, but a caller catching the app's exception by
name would have sailed past a runaway.

*Depletion with transport and heat - done, for inventory and power.* The
roadmap named the gap in its own words: depletion power "needs an explicit
connection to the evolving coupled study, rather than remaining connection
constants." A burn stated its power in the engine's configuration file while
the heat balance beside it read the study's, and nothing required them to
agree - so a load-follow burned fuel at a constant nobody was running at.
`power_from` names the quantity instead; with `carry_state` the burn fissions
at the study's own power step by step, and the adapter declares the port from
the name alone so the power cannot go undelivered and read as zero.

`tests/check_coupled_burn.py` burns one pin three ways in real OpenMC: 250 W,
500 W, and a load schedule of 500, 500 and then shut down. Every step is handed
exactly the power the study was running at. Every burning step destroys
**3.7617e10 U-235 atoms per joule to within 0.08%**, whatever the power and
however late in the burn; that is 1.205 atoms per fission the energy requires,
a capture-to-fission ratio of 0.21, which is what thermal U-235 does. The
shut-down day destroys none - U-235 actually *rises* by 3e10 atoms, which is
plutonium-239 alpha-decaying back into it, chain physics showing through at
zero power.

It found a defect of the worst kind: a feature that had never worked. A
carried burn had never survived its second transport. After one step the fuel
holds every fission product the chain made - about a thousand nuclides - and
the transport library here has neutron data for five, so the second transport
stopped on hydrogen-2. OpenMC's own depletion keeps chain-only nuclides in its
inventory and out of its transport; the app wrote them into `model.xml`, which
OpenMC reads in preference to its own filtered files. Nothing had caught it
because the burnup check ran all its steps inside one invocation and the
carried check only decayed caesium, and every transport built from a published
inventory had only ever been handed synthetic ones. `g4native.transportable`
applies OpenMC's rule in both places now. The inventory is not trimmed - the
registry holds every nuclide - the transport just does not see what it cannot
transport.

And the first measurement of it was wrong in a way worth remembering: it
subtracted each burn from a starting count worked out by arithmetic, got a 9%
spread in atoms per joule between powers, and one constant offset explained all
three cases to four figures. The arithmetic count was 0.051% below OpenMC's -
nothing against the fuel, a sixth of a three-day burn. Measured against the
solver's own count at each step boundary the spread is 0.08%.

What is not claimed: per-cell temperatures reach a transport (stage 4's coupled
check) but have not yet been run through a burn - here the pin burns at its
body temperature.

### Stage 7 review corrections - 11 September 2026

An incomplete refinement no longer disappears from qualification: the estimate
retains rejected and failed ladders, and cannot report resolved/qualified from
only the surviving ladders. An explicitly requested restart comparison must
also complete successfully before the estimate qualifies; an unrequested check
remains optional. The shipped-study sweep now fails unresolved or skipped files
and checks exact coverage of the requested set, including an explicit subset.
Its success statement refers to the shortened run it actually evaluated.

Engine checkpoints now serialize provenance, so a precomputed solver's version
and data-library record survive JSON restart without rerunning the solver.
Restoring a rejected step restores that record; ordinary between-sweep rewind
retains iterative metadata. Older checkpoints without the key remain readable
and correctly report unknown provenance.

Twelve regressions live in the existing `test_qualify.py` suite under
`QualificationFailuresStayVisible`, `ShippedStudySweepRequiresEveryCheck`, and
`ProvenanceSurvivesRestart`. These corrections do not constitute a claim that
the separately reviewed stage 1–6 physics and coefficient-restart defects have
been repaired.

### Stages 1-7 repairs and desktop verification - 12 September 2026

Defect mapping and test evidence for this pass lived in `problems.md` and `MULTIPHYSICS_ROADMAP.md`, both deleted on 12 September 2026 when the direction changed; git history holds them. The regressions themselves are the durable record. Added 15 regressions in `tests/test_roadmap_repairs.py`, registered in `tests/run_all.py`. Backend fixes cover local enthalpy, source ordering/ownership, contact mechanics, shared-material iteration, coefficient/provenance restart and mesh direction. The final 44 repair/contact/gap tests pass. Real-widget GUI tests pass for 368 settings and scrolling. Saved-study loading now preserves physics and clears stale results; all 27 supplied studies are checked. A real desktop run of 27_converge_plate.json completed seven refinement runs over the saved 4000 s clock, displayed 725.353 +/- 0.102 K extrapolation and 7.96e-16 interface residual, and opened the result plot. App left displaying that plot. Broader experimental/general-3D ambitions are not claimed complete. No commit was made then (the work was committed on 12 September as `297634e`); unrelated concurrent autofill/LLM changes preserved.
