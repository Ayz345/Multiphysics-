# Multiphysics and Radiation Tools

Two programs from one folder: **Multiphysics**, the system simulator, and **Radiation Tools**, the Geant4 project builder and NAA workspace it grew out of.

A desktop app for describing a physical system and evolving it in time. Fill a
geometry with real matter, say what you want to know, and it works out which
physics has to run and how the pieces feed one another - heat, chemistry, fluid
flow, mechanics, radiation transport, corrosion, phase change, control loops,
reliability and cost advancing together on one clock.

The catalog carries **50 capabilities across 83 methods**, spanning mechanics,
fluids, chemistry, materials, nuclear, electrical, environment, biology and the
non-physics half - control, reliability, economics and waste.

*What kind of question this is* is its own axis, because most questions are not
a forward run. **16 study types**: watch it happen (transient), find where it
settles (steady state), when it crosses a line (event), how long it lasts
(lifetime), the value that works (design point), the best one (optimise), map a
range, what matters (sensitivity), what matters alone and together (sobol), how
sure we are (uncertainty), match measurements (calibrate), compare two, the
worst case (bound), what to include (screen), check nothing moved (regression),
and whether the answer is the physics or the mesh (converge).

Simple physics is solved in-process. Where a problem needs a real solver the app
drives one natively - **Cantera, OpenMC, CalculiX, OpenFOAM, pycalphad** and a
built-in mesh FEM path - preparing native input, invoking the solver and reading
its output back onto the same timeline.

**Geant4 is one engine among those, not the frame around the app.** It is also
where the app started, and that tooling is still here in full: it generates,
builds and runs complete Geant4 C++ projects, and a neutron-activation workspace
turns an irradiated sample into a synthetic HPGe spectrum. You need Geant4
installed (plus CMake and a C++ compiler) only to build and run generated
projects - not to describe a system, and not to generate a project.

For coupled-system accuracy controls, analytical checks, transport verification
and remaining scientific limits, see [Scientific validation](SCIENTIFIC_VALIDATION.md).
Passing the software checks does not establish physical validity for an arbitrary study.
For how the work was done, the measured baseline it started from and what each
stage built and measured, see [Process and results](docs/PROCESS_AND_RESULTS.md).
For directions the project may take next, see [Future plans](docs/FUTURE_PLANS.md).
The six native solver bridges - Cantera, OpenMC, CalculiX, OpenFOAM, pycalphad
and `meshfem` - with their connections, setup and verification status, are
documented in [Engine integrations](ENGINE_INTEGRATIONS.md).
What a run can be looked at and written out as - mesh fields cut open, profiles
through time, a self-contained HTML report, VTK for ParaView - is in
[Visual output](VISUALS.md).

## First-time setup (Windows)

Only the first two steps are required. The app runs, describes systems and
solves its in-process physics with Python, NumPy, SciPy and scikit-fem; each
engine is needed only by the studies that call it.

1. **Install Python** from https://python.org/downloads - tick
   *"Add python.exe to PATH"* during install.
2. **Install NumPy, SciPy and scikit-fem**, which the integrators and the
   finite-element backend run on:
   ```powershell
   python -m pip install -r requirements.txt
   ```
3. **Make the programs launchable** - creates Desktop and Start Menu shortcuts for **Multiphysics** and **Radiation Tools**:
   ```powershell
   powershell -ExecutionPolicy Bypass -File .\create_shortcut.ps1
   ```
   A shortcut made earlier as "Geant4 Project Builder" still works and opens Radiation Tools.

After that, launch either program like any other from the Desktop or Start Menu.
No terminal needed.

### Engines, as you need them

| you want to | install |
|---|---|
| build and run generated Geant4 projects | Geant4, once, 30-90 min: `powershell -ExecutionPolicy Bypass -File .\install_geant4_windows.ps1` (plus CMake and a C++ compiler) |
| run chemical kinetics, neutronics or CALPHAD equilibrium | `pip install -r requirements-engines.txt` and `-r requirements-thermo.txt` |
| run structural or thermal FEM, or CFD | CalculiX and OpenFOAM - see [Engine integrations](ENGINE_INTEGRATIONS.md) |
| let two solvers that mesh one body differently exchange values on their meshes | preCICE, in WSL - one `conda create` line in [Engine integrations](ENGINE_INTEGRATIONS.md#running-it); without it such a study is reported unavailable |

Generating a Geant4 C++ project needs no Geant4 install; building and running
one does.

## Using it

The app opens on **System model**, which is the app. The Geant4-specific
tooling it grew out of is still here, because it still does its job, under
**Tools** in the header: **Geant4 project** and **NAA simulation**.

**System model** - fill a geometry with molecules and watch what it becomes:
transport, chemistry, heat, flow, mechanics, diffusion and lattice damage
evolving together on one clock. It works differently from Radiation Tools' Geant4 and NAA workspaces - a
guided sequence of questions rather than a rail of pages - and has its own
section below.

**Geant4 project** - build and run a Geant4 simulation:

1. **Project** - name, World size and material.
2. **Materials** - custom materials from specific isotopes with set abundances
   (enriched uranium, B-10 boron carbide, and so on). Built-in NIST materials
   are always available and need no setup.
**NAA simulation** - activate a sample and see what the detector records:

A. **Sample** - composition, neutron flux and the
   irradiate/decay/count schedule. Produces `emission.csv`: the gamma lines the
   sample emits while being counted. Pure analytic physics, no Geant4 involved.
B. **Spectrum** - turns those lines into a synthetic HPGe spectrum:
   pick a detector preset, channel count and gain, add background, pile-up,
   gain drift and counting noise, and export `spectrum.csv` plus
   `peak_labels.csv` (the ground truth for a benchmark). Drag a box on the
   plot to zoom into an energy range, right-drag to pan, double-click to reset.

   The detector response can come from either a parametric model or a real
   Geant4 simulation. To measure your own detector:

   ```
   python make_response.py generate    # writes the Geant4 project
   python make_response.py build       # compiles it
   python make_response.py test        # one energy, sanity checks
   python make_response.py sweep --grid dense --adaptive
   ```

   Then press "Load Geant4 response" on the Activation tab and pick the
   resulting `response_matrix.json`. Efficiency, peak-to-total, the Compton
   continuum and the escape peaks all come from transport through your actual
   geometry. Resolution stays adjustable here, because Geant4 reports energy
   deposited rather than pulse height: Fano statistics and preamplifier noise
   are applied afterwards. "Curves" plots the measured response against the
   parametric one.

   For true coincidence summing, simulate whole decays instead:

   ```
   python make_response.py nuclides --decays 500000
   ```

   This puts each radioactive nucleus in the sample and lets Geant4 decay it,
   so every gamma, X-ray, beta and annihilation photon from one decay is
   transported in a single event and summed into one pulse. Coincidence
   summing, sum peaks and depleted singles then appear on their own, using
   Geant4's ENSDF-derived decay tables rather than hand-entered cascade data.
   Load the resulting `nuclide_library.json` with "Load decay library".

   The bundled nuclear data remains provisional and must be checked against
   IRDFF-II / ENSDF before publication.
2. **Geometry** - boxes, spheres and tubes, with inner radii so they can be
   hollow shells. *Add layered shape* builds concentric shells in one step.
   A preview beside the table redraws as you work, showing the beam, sensitive
   volumes, and anything sticking out of the World. Switch between the 2D
   cross-section and a 3D wireframe: drag to pan or orbit, wheel to zoom,
   double-click to reset.
3. **Source** - particle, energy, position, direction.
4. **Physics** - reference physics list.
6. **Run Control** - stop after N events, or as soon as a chosen particle is
   produced; count particles; kill particles. This becomes C++ in the generated
   project, because Geant4 macros cannot express conditions or counters.
6. **Generate** - pick an output folder, then:
   - **Generate Project** writes the C++ project,
   - **Build** compiles it,
   - **Build & Run** compiles and runs it, streaming output into the log.

The Geant4 install box is auto-detected. The app sets `PATH` and all the
`G4...DATA` dataset variables itself, so you don't have to configure the
environment in each terminal session.

## System model

This is the core of the app: **what does this system become over time.** The
Geant4 pages answer the narrower question of what the radiation does here, and
feed this one.

Radiation transport is an input to that question, not the frame around it. A
transport code has no notion of a chemical bond: it sees so much hydrogen and so
much oxygen, and whether those atoms are arranged as water or as loose gas makes
no difference to a photon crossing them. For transport that is exactly right. For
everything that happens next it is useless - a bond cannot break if the model
does not know a bond exists.

So this workspace fills the geometry with **molecules**, and evolves it. The
Geometry page uses the same shapes, the same dialogs and the same 2D/3D preview
as Radiation Tools' Geant4 project pages, and keeps its own geometry. The two
programs share no file. Every body can hold matter. Reshape or rename something
and its contents follow it.

This workspace does not work like Radiation Tools' two workspaces. They are tool panels: you know
what you are doing, so you go to the page that does it. Here you usually do not
yet know what you want to describe, and a rail of pages full of empty tables
tells you nothing - every screen looks like a form waiting for somebody who
already has the answers.

So it has no rail. It is one question at a time, in the middle of the screen,
with the reason it is being asked. Answer and the next one arrives by itself.
The strip along the top is the only navigation: it shows how far through you
are, colours itself by which of the three acts you are in, and takes you back
if you click a step you have already done. Number keys pick an option, Enter
moves on.

**Act one - the system.** What exists.

1. **Molecules** - the substances that exist. A molecule is a formula, a density
   and a phase; the molar mass and the elemental breakdown follow from the
   formula. Formulas may nest and may be hydrates: `Ca(OH)2`, `CuSO4*5H2O`. The
   library has water, common polymers written as their repeat unit, metals,
   oxides, gases and the usual radiolysis products; add your own.

   A molecule may also state **which isotopes it is made of**, because that is
   often the whole point: natural boron carbide and 90% B-10 boron carbide look
   identical in a table of elements and behave nothing alike. Press *Set
   isotopes* and write one `El-A = percent` line - anything left out becomes the
   balance, so `U-235 = 4.95` is the whole of an enriched fuel. The molar mass,
   the elemental breakdown and the `G4Element` all follow from it: where you
   enrich something the generator writes explicit `G4Isotope`s instead of a NIST
   lookup, and where you do not it uses the natural composition as before.
   Enriched entries are marked in the library, and the built-in ones include
   heavy water, three enrichments of UO2, depleted UO2, B-10 boron carbide and
   Li-7 fluoride.
   **Reactions and yields** is where what those substances *do* is written:
   the reaction set, the species that exist only inside it, the radiolysis
   yields and the diffusivities. Four settings that belong to the model rather
   than to any one body, which is why they are here rather than on the
   geometry. Every species named is checked against what the bodies actually
   contain before it is accepted - a reaction naming something no mixture holds
   is the commonest way to get an answer of zero, and finding that out on the
   contract page is finding it out late.

2. **Geometry** - the bodies, and what fills them. Add volumes and layered
   shapes exactly as on the Geant4 project pages - it is the same volume list
   and the same dialogs, so a shape added in either place appears in both.
   *Import CAD* brings in a shape that is none of those (see below). What
   this page adds is *contents*: instead of picking a material name, you fill a
   body with a mixture of molecules at relative amounts, on a mole or a mass
   basis, and set its temperature and which physics it takes part in.

   Writing that out by hand is the right description and a tedious way to say
   "316 stainless", so *Pick a material* offers about forty ready-made ones -
   coolants, fuels, alloys, moderators, absorbers, shielding, gases, plastics
   and detector crystals - searchable, and each one showing what it is made of
   and which isotopes it carries. Picking one writes the composition lines for
   you, which you are then free to edit: it is a starting point, not a wall.
   Alloy compositions are nominal, not a certificate for any particular heat of
   metal, and trace elements below about half a percent are left out - which
   matters for activation, so put them back by hand if that is what you are
   modelling.

   **Set movement** gives a body somewhere to go. A volume's position was a
   number decided once, which cannot express the interesting thing about a
   control rod: it is somewhere different at the end of the run than at the
   start, and *where* is usually the answer rather than an input. So a body may
   carry motions, each naming a position axis or a dimension and giving a
   formula for it:

   ```
   Rod    pos.z    = -40 + 40 * min(t / 3600, 1)      a programmed withdrawal
   Rod    pos.z    = -40 + 0.5 * (T_Core - 560)       a rod that chases power
   Tank   half_z   = 20 - 2 * t / 86400               a level that drains
   ```

   The first is a function of time. The second is a function of something the
   model works out as it goes, which is the point - a rod driven by the
   temperature it is controlling is a feedback loop through the geometry, and
   there is no way to write that as a fixed number. The dialog lists every
   signal a formula may use, so you can see what is on offer rather than guess;
   formulas are the same restricted arithmetic used everywhere else in the app,
   parsed and rejected rather than handed to `eval()`. Limits and a drive speed
   can be set, and a motion is checked as you type - a typo in a signal name is
   reported with the list of real ones.

   When anything moves, a **time slider** appears under the preview: drag it and
   the bodies go where their formulas put them, so you can see whether a motion
   does what you meant before anything runs. Scrubbing draws a copy, so it never
   rewrites the geometry the Geant4 pages describe. A body driven by feedback
   sits at its starting place there and says so, because there is no honest
   answer until a run has produced the signal driving it.

   Two things to know before relying on a moving model. Moving a body changes
   the transport problem, so Geant4 has to be regenerated and rebuilt when the
   geometry moves - far more expensive than re-running it with a different beam
   energy. And which bodies touch is worked out from the shapes, so a body that
   moves can change the contact map under the heat and diffusion couplings;
   contacts are found once at the start unless something re-runs them. Rotation
   is not offered, because nothing in the project generator supports it. Beside the
   table is the 2D/3D preview, with bodies holding matter drawn in colour and
   empty ones ghosted, plus a list of which bodies touch and across how much
   area. Contents are keyed by name and survive reshaping and renaming.

**Act two - the question.** What you want to know. No physics is mentioned.

3. **What kind of question is this?** Not what physics - what you are trying to
   find out. Watch it happen, find where it settles, find when it crosses a
   line, find how long it lasts, find the value that works, find the best one,
   map a range, find what matters, find how sure you are, match measurements,
   compare two, find the worst case, find what to even include. This one answer
   reshapes everything after it.
4. **What do you want to know?** Goals, in your own words. A goal points at a
   quantity in a body, and optionally at a *limit* - a yield strength, a dose
   limit, a melting point - which turns it from a number into pass/fail with a
   margin. That is usually what was actually wanted.
5. **How defensible does this need to be?** Rough sizing, design work,
   publishable, or a licensing case. One answer, and it moves every default
   underneath: which fidelity gets recommended, and how loudly the last screen
   speaks.
6. **Is anything acting on it from outside?** Conditions the system is under,
   as opposed to physics it works out: ambient pressure (ticked already, at one
   atmosphere, because almost everything has one), a heating power in watts, a
   dose rate, a displacement dose rate, an applied stress or force, an imposed
   strain rate, a neutron flux, a current. Each has its units on it and a few
   typical values you can click - *1 atm*, *PWR primary, 155 bar*, *vacuum*.
   Setting one settles it for good: an effect you have stated **owns** its
   quantity, so the app stops asking where it comes from.
7. **Do you already have anything?** Measurements, a datasheet, an operating
   log, a previous run. This changes the model rather than decorating it - a
   measured property is not computed, and measurements make a fit possible.
   Asked here rather than at the end, so you are not walked through forty
   questions before discovering the answer to one was on a page you had open.

**Act three - the model.** What your question implies, worked out for you.

8. **One screen per question the resolver raised.** They appear only where a
   real choice exists, or where nothing in the model can work a number out, and
   they are asked the way a person would ask them - *"What is heating it in
   Core?"*, not *"What produces heat_source in Core?"* - with the candidates the
   catalog found, what each will and will not tell you, and what it costs. The
   first option is usually the plainest one: a heating power in watts, rather
   than a dose rate you would have to convert.
   Answering one changes the model, so the questions after it change too.
9. **This is what would run.** Every piece, in which bodies, by which method,
   and *why* it is there. Double-click any of them and the same screen that
   chooses the method also sets its constants - the activation energy, the
   geometry factor, the heat of reaction - each with its unit, its range and
   what it is for. There are 311 of them across the catalog, and they are the
   numbers that decide the answer: picking creep without saying which alloy is
   not picking creep. Anything a study carries that the catalog does not know
   about is kept rather than discarded, so a model written in Python survives
   being opened here. Below it the coupling graph, derived rather than
   drawn: two catalog entries named the same quantity and the resolver matched
   them body by body. Double-click anything to change how it is computed.
10. **And this is what it will not tell you.** Along with what the model is
    under, and whether anything reads it - stating an ambient pressure on a
    model with no mechanics is reasonable, and being told it went nowhere is
    better than wondering later whether it did anything. What will run, the limits of
   every method chosen quoted verbatim, what is missing, and what it costs. A
   model should say what it cannot answer before it runs, not after.

None of that is scripted. Every question, option and warning is read out of
`g4catalog.py`, where each phenomenon describes itself as data - what it can
tell you, what it needs first, and in what units. One rule generates the whole
interview: *a quantity that is needed and has no owner is a question, and
answering it may need further quantities.* Seeded with your goals, that walks
outwards until nothing is unowned. Adding a capability entry to the catalog
gives the app a new branch of questions and a new set of couplings without a
line of interface code changing.

### Describing it in words

Those questions usually have one answer between them: a paragraph you could
say out loud. **Describe it in words**, at the top right of the System
workspace, hands that paragraph to a language model running on your own
machine and lets it answer the interview with it.

It answers the interview and nothing else. **Your geometry stays yours** - the
bodies, their shapes and what fills them are described on the Molecules and
Geometry steps, by the person who knows them, and this cannot write to any of
it. It reads their names, so that a goal can be about a body and the resolver
has something to resolve against, and the dialog says which bodies it is
reading so you can check what it picked against what is there.

The model is used for exactly one thing - mapping your prose onto the
vocabulary the catalog already defines - and nothing it says is taken on
trust. A quantity that is not in the catalog is snapped onto the nearest one
that is, or dropped. A limit quoted against the wrong quantity is removed and
the goal survives without it. A body name nothing is called becomes
"anywhere". Every correction is listed for you to read, and **nothing is
changed until you press the button**: the whole proposal, its corrections
included, is shown first.

It works in focused stages: goals, conditions and clock, resolver questions in
small batches, explicitly stated method constants, and a deterministic
preflight. The study is resolved locally by the same resolver the interview
uses, and the questions *that* raises are put back to the model with the
candidate methods the catalog found. So what lands is a study that has been
through the same rules you would have been walked through, with every answer
still yours to change.

Every proposed goal, load, run length, method, and method setting needs source
words from your description. Numeric values are then parsed from those words
with deterministic unit conversion. A 7B may write 1e11 while quoting "about
1e14 n/cm2/s", or turn 0.4 ms into 0.4 s; the app corrects both and says so.
Unsupported guesses are dropped. For a many-region reactor, the preflight also
calls out global loads, goals with no region, catalog constants still at their
defaults, failure studies without limits, and timed actions or measurements
that the current study representation has not encoded.

The included manual Qwen exercise builds a 16-region boiling-water-reactor
style system and checks scram, station-blackout, and lifetime descriptions.
It is intentionally outside the fast test suite because it runs the real local
model. Timed event profiles remain a review item: when prose says a pump coasts
down or ECCS starts after 30 seconds, the proposal now says plainly that a
constant load cannot represent that event.

Nothing leaves the machine. The client rejects non-loopback server addresses.
It speaks to two kinds of local server - Ollama,
and anything offering the OpenAI API (LM Studio, `llama.cpp`, vLLM) - over
plain `urllib`, with no third-party dependency and no key. Press **Find one**
and it looks for a server on the usual ports; if none answers it says which to
install. If you have none, the feature is a button that reports there is no
model, and the interview works exactly as it did before.

```
ollama pull qwen2.5:7b-instruct
```

is enough: that is what it was built against, and it takes about ten seconds to
read a paragraph, on a laptop, with nothing on the GPU. It picks `dbtt_shift`
out of a hundred quantities from the word "embrittle". It is still a 7B - read
the *Corrected or dropped* list before pressing the button, and check the
method it chose on the review step, which is the one place it reasons about
physics rather than vocabulary.

The catalog is still wider than what is built, and methods with no backend are
listed rather than hidden, marked *not built*. A catalog that quietly omitted
them would make the app look finished and leave you to discover the hole after
choosing. **73 of its 83 methods can currently be built**; the rest are
described and honest about it. Six of the ten that cannot are satisfied
by pointing at an external program - a mesh solver, a Monte Carlo code, a
chemistry engine - which is a configuration question rather than missing
physics. What is genuinely absent is spatial neutronics, radiative view
factors, cost and waste.

Ten of the seventy-three are physics that already existed in `g4blocks` and
`g4physics` - a PID controller, a trip, a decay chain, defect hardening, a
convective link, a conduction bar, a diffusion slab - reachable because
`BlockDomain` translates a block's own port names into catalog quantities. That
is a translation layer, not new physics, and the map is written out per block
rather than guessed: `q`, `out`, `over` and `tau` are not quantities, and
pretending they were would connect things that should not be connected. The map
carries a unit conversion too, because a block reports in whatever units its
author liked - the swelling block speaks in per cent and megapascals into
catalog quantities defined as a fraction and pascals, and a translation layer
that does not translate units is not one.

Whether a method is buildable is not a flag anybody writes. It was, and it
drifted: fourteen methods carried `implemented=True` with nothing behind them,
so the review page called them ready, the contract page said nothing was
missing, and the compiler then refused the study. Now a backend *registers*
itself and `Method.ready()` asks that registry, so the four places that ask the
question cannot disagree.

### Running it

The **Contract** page compiles the study and says whether it can run before it
runs - what wired up, what did not, and what will read zero because nothing
produces it. Press Run and it goes, on its own thread, with the engines' output
streaming into a log; at the end each goal is answered in the words it was asked
in, with a PASS or FAIL against its limit where it had one.

Three pieces sit under that button.

**Domains share one state vector.** Chemistry, heat, diffusion and damage used
to be four branches of a single method, which worked and could not grow. Now a
domain *claims* a named group of slots and any other domain can find that group
and add to it - `SpeciesInventory` owns the amounts, `ChemistryKinetics` adds
reaction terms, `RadiolysisG` adds production, `SpeciesInterface` adds flow
between bodies. The set is open, and the integration is exactly as tight as it
was: the chemistry still reads the temperature the heat balance has reached at
that substep. That is not a claim - `g4domain` reproduces the old monolith to
the last bit on a case with conduction, diffusion, radiolysis, damage and defect
kinetics all switched on.

**Engines are a general idea, not a Geant4 idea.** An engine is any code that
can be handed the geometry, what each body is made of, and the quantities it
says it needs, and hand back the quantities it says it produces. `CommandAdapter`
runs an arbitrary program and talks to it in JSON, so a code this app has never
heard of takes part by reading one document and writing another:

    ->  {"protocol": "g4exchange/1", "usage": "per_step", "t0": 0, "t1": 60,
         "wants": [{"quantity": "dose_rate", "region": "Core"}],
         "regions": [{"name": "Core", "mass_kg": 1.1, "temperature": 900.0, ...}],
         "inputs": {"temperature": {"Core": 900.0}, "k_eff": 1.02}}

    <-  {"protocol": "g4exchange/1", "values": {"dose_rate": {"Core": 1.5}}}

There is also a table adapter - point at a file some other code wrote earlier -
a formula adapter, and a Geant4 adapter, which is one of the four rather than
the shape of the interface. Each is used in one of four **usage modes**:
once before the clock, every macro step, on a trigger, or once at the end.

**Five solvers need no wrapper at all.** Cantera, OpenMC, CalculiX, OpenFOAM
and pycalphad are driven directly: they get native input prepared for them,
are invoked, and have their native output read back. You point at a connection
JSON on the method review page, press **Check**, and it tells you there and
then whether that solver can be reached - rather than at the end of a compile.
What each can be asked for, how to set one up, and - separately - which of them
has actually been checked against a real solver on this machine are all in
[Engine integrations](ENGINE_INTEGRATIONS.md). Implemented is not the same as
installed, and neither is the same as validated for your problem.

**A solver does not have to run on this machine.** `runtime` picks where the
work happens: `native` for something installed here, `docker` for a Linux
image, or `wsl` for a WSL distribution. That last one exists because some
solvers have no Windows build at all - OpenMC is one, and it runs here through
a distribution, against a published criticality benchmark.

**And for anything genuinely fast, an engine reports a coefficient rather than
a value.** OpenMC can be asked for the Doppler coefficient - it runs the
eigenvalue twice, at the fuel temperature and above it - and point kinetics
then follows a power excursion in milliseconds having run the transport code
twice, rather than once per millisecond.

**In the KRUSTY free run, OpenMC runs live at a cadence, not at every step.**
Its heating shape is recomputed on the clock about every 60 s of model time,
and k is computed at named points of the run as a check beside the reactivity
feedback, which stays on OpenMC's own sensitivities, computed before the run.
OpenMC at every 5 s step was measured and set aside: one eigenvalue to 1 cent
costs 2,587.8 s. See [Process and results](docs/PROCESS_AND_RESULTS.md),
stages 8 and 9.

**An engine still steps at its own pace, but stops being a staircase.** A Monte
Carlo run cannot be asked for a derivative, so the engine itself has to stay
outside the state vector and step at a macro cadence. What goes *inside* is a
stand-in: between calls the engine's answer is carried as a local linear
response in the quantities it consumes - `dose_rate(T) = dose_rate(T0) +
d(dose_rate)/dT * (T - T0)` - evaluated at whatever the integrator has reached
at that substep, and re-fitted the next time the engine really runs. The slope
is the secant between the last two calls, so nothing extra is run to get it,
and an adapter that can report its own sensitivities may supply them instead.

That is worth a great deal. On a strongly coupled case, against a reference
with the engine called every second:

| macro step | coupling | engine calls | error |
|---|---|---|---|
| 60 s | held flat | 10 | 7.65 K |
| 60 s | **surrogate** | 10 | **0.74 K** |
| 30 s | held flat | 20 | 3.70 K |
| 30 s | **surrogate** | 20 | **0.08 K** |
| 10 s | held flat | 60 | 1.14 K |

Same engine cost, 10x to 49x less coupling error - and a 60 s surrogate beats a
10 s staircase with six times fewer calls. Two limits are enforced rather than
assumed: with one call there is no slope, so it behaves exactly as a held
constant until a second gives it one; and the step it may take is capped at the
size of the last change the engine actually reported, so it flattens at the
edge of what has been measured instead of carrying a straight line into
territory nobody sampled. The contract page says how often that clamp fired,
which is the signal that the macro step is too long.

**For anything genuinely fast, the engine supplies coefficients rather than
values.** A surrogate smooths an engine's *answer*; it cannot make a Monte
Carlo run resolve a prompt jump, because the physics moves in milliseconds and
the code takes minutes. The way out is the one reactor dynamics already uses:
ask the expensive code for *how things respond* - a Doppler coefficient, what a
centimetre of rod is worth, the delayed fractions and the generation time - and
put the equations those coefficients belong to inside the state vector, where
the integrator solves them at whatever resolution it needs.

`PointKinetics` does exactly that:

    dn/dt   = (rho - beta)/Lambda * n + sum_i lambda_i * C_i
    dC_i/dt = beta_i/Lambda * n - lambda_i * C_i

with `rho` rebuilt at every substep from the fuel temperature in the shared
state and the rod's position from its own motion formula. Generation time 2e-5 s
beside a precursor that decays over a minute is six orders of magnitude in one
system - stiff by construction, which is what `ros2` is for. A 40 cm withdrawal
over two seconds, transport asked ten times in twenty seconds:

    solver step 0.05 s, transport asked every 40th step
       transport calls: 10       model samples: 401
       t=0.00  rho=   0.0 pcm   power=1.000   T=293 K
       t=1.00  rho= -32.8 pcm   power=1.135   T=306 K
       t=2.00  rho= -70.7 pcm   power=1.334   T=321 K
       t=5.00  rho=-186.7 pcm   power=1.147   T=368 K

The ramp is resolved in forty samples rather than two, and the feedback closes
inside one implicit solve instead of across a macro step. Two supporting pieces
make that work: domains publish source terms in a pass *before* derivatives, so
fission power reaches the heat balance in the same substep rather than one late;
and an engine re-runs on **drift** - when the quantities it responds to have
moved further than the step it was last fitted over - rather than on a clock, so
a rod withdrawal triggers a fresh transport run and the quiet hour afterwards
does not.

What point kinetics is not is a spatial calculation: it assumes the flux shape
holds, so it is wrong wherever the shape is the story. The shape is what the
engine is for, and re-running it is what keeps these coefficients honest.

**The wiring is derived, and it runs both ways.** The resolver already worked
out who owns each quantity and who needs it; the compiler walks that list and
connects. An engine feeding a domain, an engine feeding another engine, and a
stated constant feeding either are the same call with different endpoints, so a
neutronics run feeding a thermal code feeding the model is three adapters and
two edges with none of them knowing about the others. Feedback closes: put a
transport code on the model's temperature and its power falls as the core heats.
Anything that cannot be wired is named before the run starts rather than
becoming a silent zero.

### Where the constants come from

A model needs a great many numbers nobody wants to be asked for: a thermal
conductivity, a specific heat, an elastic modulus, a melting point, an
absorption cross section. Most cannot be derived - they are measurements - so
the app sources them instead of asking, and says which of five ways it got each
one:

| | |
|---|---|
| **stated** | you set it on the mixture. Nothing overrules that. |
| **measured** | a value for that substance, or for that whole material, is in the bundled table |
| **derived** | computed exactly from composition - cross sections, where a macroscopic value genuinely is the sum of its parts |
| **mixed** | combined from measured components by that property's own rule |
| **estimated** | a correlation from something else known - Dulong-Petit, Wiedemann-Franz |
| **class** | a placeholder for that kind of material. Better than nothing, and worse than everything above. |

Using the wrong mixing rule is a quiet way to be wrong, so each property has its
own: specific heat is additive per kilogram, conductivity takes the geometric
mean between its parallel and series bounds, elastic moduli take the
Voigt-Reuss-Hill average, and both bounds are reported so the spread is visible.
**A measured value for the whole material beats any rule** - 316 stainless
conducts about 16 W/m/K while a mean over iron, chromium and nickel says eighty,
because alloying scatters electrons and no rule over pure-metal values knows
that. The alloys, concretes and salts carry their own measured values for
exactly this reason.

Cross sections are the case where nothing has to be looked up at all. A
macroscopic cross section is the sum over what is actually present, and the
isotopic composition is already known because a molecule may carry its
enrichment - so the numbers come out right without anybody typing one:

| | Σa (1/m) | mean free path |
|---|---|---|
| Light water | 2.22 | 45 cm |
| Heavy water | 0.0096 | 104 m |
| Graphite | 0.030 | 33 m |
| Boron carbide, natural | 8 385 | 0.12 mm |
| Boron carbide, 90% B-10 | 39 940 | 0.025 mm |
| Cadmium | 21 920 | 0.046 mm |

Thermal (2200 m/s) only, and the fissile fraction comes out of the same sum:
Σf/Σa rises from 0.56 for natural UO2 to 0.80 at 4.95% enrichment.

Where a property moves enough with temperature to change a conclusion it is a
curve rather than a number, interpolated at whatever temperature the model has
reached: UO2 conductivity falls from 7.6 to 2.3 W/m/K by 2000 K, stainless
rises by half to 1000 K, Zircaloy-4 goes 12.7 to 22 W/m/K. On a 40 kW fuel-and-
cladding transient that is worth 650 K in the fuel and 1200 K in the cladding
against holding everything at room temperature, so it is not a refinement.

Cross sections move too, and that part **is** derivable: a 1/v absorber goes as
one over the neutron speed and the most probable speed goes as the square root
of the temperature, so the cross section falls as 1/sqrt(T). Applied per
isotope, not per element, because U-238 is 1/v at thermal and U-235 is not -
so enriched UO2 barely scales while depleted UO2 scales nearly fully. Resonance
absorbers (Cd-113, Gd-155/157, the fissile nuclides) are left alone and the
note says which, since for those this correction has the wrong sign.

Nothing is derivable for the rest, so it is data - and data can be replaced.
Drop a JSON file in `properties/` and it is loaded at start-up and **outranks
everything built in**, because somebody who measured their own material knows
more about it than a handbook average does. A property there is either a curve
(`T` and `values`) or a single number, for a molecule or for a whole material.
The format is documented in `properties/README.md`.

The contract page lists the provenance for every body before the run, at that
body's own temperature, so a model that took a polymer's conductivity from a
class average says so without having stopped to ask. It also flags **packing**:
reactor graphite at 1.70 g/cm3 against a crystal density of 2.26 is 75% solid,
and everything that scales with how much matter is present - a cross section
above all - scales with that.

### Watching it

A run adds one more step: **Here is what it did.** The bodies in 3D on the left,
the traces on the right, and one clock under both. Drag the time bar or press
Play and the geometry moves - a rod really is where its formula put it at that
instant, and a motion driven by feedback goes where the run actually took it,
because the same `config_at` is asked with the result in hand. The bodies are
tinted by whichever quantity you pick, read at that same moment, and the cursor
slides along the traces beside them. They are two views of one instant rather
than two pictures of the same run: a number in a table is a poor way to notice
that a rod withdrew while the wrong thing was heating up.

The traces start on whatever your goals asked about, so the first thing on
screen is the answer rather than an empty plot; tick anything else the run
recorded to add it. Signals in one system routinely differ by ten orders of
magnitude, so each can be scaled to its own range, and log y is there for
kinetics. **Save what is shown** and **Save everything** write CSV.

That is the **Playback** page. Two more sit beside it on the same clock:

- **Fields** - whatever the run computed at places inside a body. A mesh field
  from a finite-element solve is shown from outside and cut open, with a plane
  you slide along x, y or z and a body you drag to turn; a profile down a pin is
  shown as steps at their real widths and as a carpet of its whole history -
  time across, position up, value in colour - so *when* is one picture instead
  of a film. Colours are held to the range the field covered over the whole
  run, so scrubbing moves the field and not the scale under it.
- **How it went** - steps accepted against steps thrown away, every
  conservation residual against the band a residual should sit in, the
  coupling effort, and which build of which solver answered.

**Report...** writes the whole run as one HTML file, every figure inside it,
that opens on a machine without this app. **For ParaView...** writes each mesh
field as VTK with a `.pvd` that plays through time. What is drawn, what the
colours mean and how they were checked is in [VISUALS.md](VISUALS.md).

### A study is a tree of runs

All sixteen kinds of question now execute. `g4studytypes.py` holds one executor
each, and every one of them does the same three things in a different order:
decide what to vary, run the model with those values, and say what the set of
answers means.

| | |
|---|---|
| map | a Cartesian grid, and the range the answer spans |
| sensitivity | one input at a time, ranked by how far it moves the goal |
| sobol | each input's share of the variance, alone and with its interactions, with 95% intervals |
| uncertainty | sampled inputs, with a mean, a spread and how good each is |
| bound | the corners of the ranges, and the worst of them |
| compare | A against B, with the difference and the percentage |
| event / lifetime | the first crossing of a limit, or "never in this run" |
| steady_state | run forward until it stops changing, and say if it has |
| design_point | a secant search for the value that reaches a limit |
| optimise / calibrate | coordinate descent on a design or on a fit |
| screen | leave each phenomenon out and rank what the answer misses |
| regression | diff every final value against a stored baseline |
| transient | one run - which is what a study of one run is, not a special case |
| converge | the same study at several resolutions, and what its answer is worth |

The algorithms are the plain ones and each says so in its own summary: a
coordinate descent finds a local optimum and does not know it, a corner search
misses a worst case inside the box, one-at-a-time sensitivity says nothing
about two inputs moving together. Better search fits behind the same interface
later without changing a study file that asked for it.

The last of them asks about the answer rather than the system. A number out of
a discretised model is the physics plus an error that depends on how finely the
body was cut and how long the steps were, and neither is visible in the number:
a ten-cell wall and a forty-cell wall both report a peak temperature to seven
figures. `converge` runs the study at several resolutions and reads the
*differences* - the order the scheme actually achieved here, the value it is
walking onto, and a band around what is left, in `g4qualify`. On the cooled
plate in `studies/27_converge_plate.json` the study as written sits 0.13 K from
a closed form it never sees; the extrapolation puts it 0.014 K away and quotes
0.10 K.

Four error sources are kept apart rather than summed, because a study whose
mesh band is 0.01% and whose material data is 20% is not improved by a finer
mesh. A distribution declared on an input is *sampled* rather than refined - on
that same plate a ten per cent uncertainty in the film coefficient moves the
answer 13.9 K against the mesh's 0.10 K, and the report names which dominates.
An engine's Monte Carlo spread is the third. The fourth is the physics the
methods leave out, which has no magnitude and is never given one: it is the
list of assumptions, and they travel out with the number.

Beside the bands sit the two questions that decide whether the number is one
at all. `conservation.ledger` integrates what crossed each body's boundary and
compares it with what the body is holding - on the energy and on every chemical
element - and `Result.balances` collects that and every other declared residual,
because an answer converged to six figures whose accounting is open is
converged onto the wrong thing. And `check_restart` runs the study whole and
again in two halves through a restart record, which is how "reproducible" stops
being a hope. `tests/check_qualified.py` does all of it on the coupled workflow
itself: mesh order 2.33, band 0.01%, step and coupling tolerance both resolved,
residual 4.5e-16, restart agreement 6.1e-14, six assumptions carried. And
`tests/check_qualified_studies.py` does it over all 27 shipped study files -
which is how two of them were found to have a goal nothing could read.

Where a workflow has no closed form to be checked against, the benchmark is
*manufactured*: choose an exact temperature field, substitute it into the
governing equation, and the source that would have produced it falls out. Feed
the code that source and the answer must be the field you chose.
`tests/check_manufactured.py` measures the true error rather than estimating
it - order 1.997 planar, 1.994 cylindrical, 2.001 spherical - and holds the
app's own quoted band against it: the finest run sits 0.031 K from the exact
answer, the band says 0.038 K, and the extrapolation lands 5e-5 K away. That
is verification. Whether the equations describe a fuel pellet is validation,
needs an experiment, and is not what any of it claims.

One of these caught something while being written. The uncertainty executor
seeded its sampler with 12345, whose first two dozen draws happen to come out
at half the spread they should - a confident answer that was wrong by a factor
of two. It now uses a seed that is not pathological, and reports how good the
mean and the spread themselves are, and says outright when the sample count is
too low for the interval it just quoted.

The old **Process**, **Run** and **Results** pages remain parked in
`retired/g4spatialpage_sim_pages.py` and are now fully superseded.

The lower-level machinery also remains available directly:
`g4regions.SystemSpec.build()` assembles a runnable model, `g4system` integrates
it, and `g4field` couples Geant4 region by region. The current GUI executes
studies through `g4compile` and `g4studytypes`; the direct model API can also
be driven from Python:

```python
import g4regions
spec = g4regions.SystemSpec.load("my_model.json")
spec.beam["mode"] = "constant"
spec.beam["region_doses"] = {"Core": 50.0}
spec.solver.update({"integrator": "ros2", "t_end": 3600.0, "dt": 60.0})
result = spec.build().run()
result.final("regions.Core.T")
```

A model saves and loads from the Geometry page, and the file keeps the reaction
set, radiation source and solver settings even though nothing edits them yet, so
anything written now still opens when those pages return.

The rest of this section describes what the model does once it is driven.

### Importing a shape from CAD

Not everything is a box, a sphere or a tube. **Import CAD** on the Geometry page
takes a mesh and makes it a body like any other - it can hold molecules, exchange
heat, accumulate damage, and Geant4 transports through it as a
`G4TessellatedSolid`.

**Export STL from SolidWorks:** File -> Save As -> STL (*.stl). In the options,
set the units to millimetres and the resolution to Fine, or set a custom
deviation - that tolerance becomes the error in your geometry from then on. For
an assembly, tick *Save all components in a single file*; the import dialog can
split it back into separate bodies, each of which can then hold different matter.

`.stl`, `.obj` and `.ply` are read. **Native `.SLDPRT` and `.SLDASM` are not**,
and neither are STEP, IGES or Parasolid: they are B-rep formats that need the CAD
kernel itself to evaluate, which is a far larger dependency than this app
carries. Pick one of those and the dialog says so, and says what to export
instead.

On import the mesh is measured and checked before anything is committed:

| | |
|---|---|
| volume and extent | compare against the mass properties your CAD reports |
| closed surface | an open surface has no well-defined volume, and Geant4 will track straight through the hole |
| winding | inward-wound facets are detected and corrected |
| triangle count | Geant4 searches facets at every boundary crossing, so a very fine export transports slowly |

An STL carries no units, no placement and no useful name, which is why the
dialog asks for them. Each imported body is written out as its own STL beside
the source file, and the project generator copies those into the built project,
so a generated project builds and runs without this app.

One real limit: **a mesh does not couple to its siblings.** Working out how much
surface two arbitrary CAD bodies share needs a mesh intersection, and a guess
from bounding boxes would be wrong exactly where it matters. Interface areas are
found for nested and concentric bodies; put a mesh inside a mother volume to
couple it, or accept that it exchanges no heat or species with the bodies beside
it.

### One description, used twice

A region's mixture becomes two things from the same numbers:

    mixture -> elements and weight fractions -> a G4Material for transport
    mixture -> moles of each species         -> the initial state for chemistry

That is the whole point of describing matter as molecules rather than as a
material name. The geometry Geant4 transports through and the system the
chemistry evolves cannot drift apart, because both are generated from one
source. Put water in a region and Geant4 sees H2O at 1.0 g/cm3, while the
chemistry sees 55.5 mol/L of a species that reactions can consume.

### What runs at the same time

Inside one time integration, sharing one state vector:

| | |
|---|---|
| transport | Geant4 deposits energy region by region, once per macro step |
| chemistry | mass-action kinetics on the molecules in each region |
| radiolysis | dose creates radicals at their G values |
| heat | conduction between touching regions, plus the deposited power |
| diffusion | species crossing the interfaces between regions |
| solid state | displacement damage and defect kinetics where matter is solid |
| neutronics | point kinetics with delayed precursors and feedback |
| mechanics | thermal stress, creep, fatigue usage, a crack growing |
| matter | corrosion, combustion, melting, transformation, grain growth, gas release, ablation |
| fluids | flow networks, natural circulation, boiling margin, dispersion, wakes |
| electrical | joule heating, battery ageing, and whether the thing still works |
| biology | dose response, excitable tissue, a population growing |

Each reads the state the others are in at that instant. The chemistry sees the
temperature the heat equation has just reached; the damage model sees the dose
Geant4 measured; the creep sees the stress the expansion just produced, and
relaxes it; the next Geant4 step transports through whatever the material has
become.

The last four rows are what make a system a system rather than a reactor. A
turbine blade's creep life, a wind turbine's blade fatigue, a battery's fade, a
tumour's survival fraction and a heat shield's recession are all the same shape
of problem - something accumulating at a rate that depends on what everything
else is doing - and they are integrated the same way, in the same vector, by
the same solver.

Couplings come from the shapes, not from wiring. Concentric shells and nested
bodies give exact interface areas; boxes meeting face to face give their
overlap. Regions that do not touch exchange nothing.

### Where the radiation comes from

Three choices on the Process page:

- **None** - chemistry, heat and diffusion still run.
- **A dose rate you state**, per region. No transport behind it, and no Geant4
  installation needed.
- **Geant4 transport**, run every macro step. The project is generated from your
  geometry with per-volume scoring switched on and each region's material built
  from its mixture, so the run reports how much energy landed in each region
  rather than one total for the whole target. It compiles on the first step and
  re-runs after that.

Two things to know before quoting a number:

* **Statistical noise enters the model as a real signal.** With N events a
  region's deposit carries a relative error of roughly `1/sqrt(N)`, and a small
  region intercepting few tracks is worse than that. Raise events per step until
  the scatter is smaller than the effect you are looking at.
* **Deposited dose is not displacement damage.** Geant4 reports total energy
  deposition, overwhelmingly ionisation for electrons and photons. The NIEL
  fraction defaults to zero so that nothing silently claims lattice damage that
  was never calculated; supply it from a NIEL table for your particle and
  energy.

### What a region is not

A region is one well-mixed box *by default*: no gradient inside it, no
transport within it. Splitting a body into layers is one way to resolve a
gradient, and *Add layered shape* on the Geometry page exists for that; solving
it as a profile with `heat.stack_1d` is the other, and once it is a profile the
composition can follow - `species_field.cell_inventory` holds an amount per
species per cell, `chemistry.cell_kinetics` lets each cell react with what it
holds until it runs out, and `species_field.transport_1d` moves material
between them. The chemistry is still homogeneous *within a cell*, so spur
chemistry - the first microsecond, while radicals are still in tracks - is not
modelled, which is precisely what G values quoted at one microsecond already
absorb.

### Choosing an integrator

| | |
|---|---|
| `ros2` | Stiff. The default, and what chemistry needs. |
| `rk45` | Adaptive, general purpose. Fine when nothing is fast. |
| `rk4` | Fixed step, no error control - for debugging. |

Radical recombination runs in nanoseconds while the bulk composition drifts over
hours. That spread is what "stiff" means, and `rk45` will crawl through it.

### How hard it works

Under the clock on the contract page are two settings that change how long a run
takes and not what it is a run of. Both may be left blank, which means the
solver's own default.

**Tolerance** (`rtol`, default 1e-6) is how close a step has to be before it is
accepted. The default resolves the fastest mode far more tightly than a slow
question needs: a reactor with a 0.4 ms neutron generation time next to a vessel
creeping over decades is nine orders of magnitude in one vector, and running that
day at 1e-5 costs four times less while moving the answers by under a kelvin. How
tightly to integrate is a property of the question, not of the app.

**Reuse Jacobian** (`jacobian_age`, default 25) is a `ros2` setting. The stiff
integrator works from a numerical Jacobian, which costs one evaluation of the
whole model per state variable - the single most expensive thing in a run.
Rebuilding it every step is not necessary, so it is reused for up to this many
accepted steps and dropped as soon as a step is rejected. This is what makes a
stiff run finish in seconds rather than minutes.

It is the one setting here that trades accuracy for speed, and the trade is
small and bounded: across the twenty worked systems the answers move by well
under the tolerance the run was asked for, and tightening `rtol` closes the gap.
Set it to **0** to rebuild the Jacobian every step - that reproduces the older,
slower behaviour exactly, and is the way to confirm an answer does not turn on
it.

**Runs at once** (`workers`) applies to any question that makes more than one
run - a map, an uncertainty study, a set of corners. Those runs do not depend on
one another, so they are spread across the machine's cores; a sixteen-sample
study finishes in about a sixth of the time on eight of them. The answer does
not depend on the setting: the runs come back in the order they were asked for
however many cores computed them, and setting it to **1** keeps everything in
one process. Leave it blank to use the machine.

### Twenty systems, worked

`scenarios/` holds twenty complete systems posed to the app end to end - a
molten salt reactor on load-follow, a fusion divertor, a repository over a
hundred thousand years, a fractionated radiotherapy plan, a battery pack
propagating, a wind farm, a turbine blade, a heart with a drug in it, a printed
titanium part, a chip, a cosmic ray on a quantum processor, a pressure vessel
under thermal shock, a heat shield, a satellite, and a car after a crash.

    python scenarios/run_all.py            all twenty
    python scenarios/run_all.py 1 9 17     just those

They are not tests. Each one prints numbers a person has to look at, and each
carries its own opinion of whether its answer is believable - that the model
ran, that it moved the way physics says, and that nothing came back as a silent
zero. Each ends by saying what it cannot tell you.

They are also the best documentation of how to drive the app from Python.

### The same twenty, openable

`studies/` holds each of them as a study file you can open in the app:

    System model  ->  Open study  ->  pick one  ->  walk forward  ->  Run

A study file carries the *system* it is about as well as the question - the
geometry, what fills every body, the reaction set, any motions, and every
constant set on every method. Nothing has to be re-entered, and the Geant4
pages show the same bodies, because there is only ever one geometry. Every
number in them is editable: double-click a method on the review screen and its
settings are there with their units and ranges.

Each file is one representative case; the scripts in `scenarios/` are where
they get swept - over barrier thickness, firing temperature, drug
concentration - which is usually where the interesting answer is.
`python scenarios/export_studies.py` writes them again.

On Windows, keep a Geant4 build folder out of `%TEMP%` and out of deeply nested
paths - MSBuild refuses to build there.

## Files

| File | Purpose |
|---|---|
| `app.py` | Radiation Tools: the Geant4 project builder and the NAA workspace |
| `multiphysics.py` | Multiphysics: the system simulator |
| `g4shell.py` | The window shell both programs share: header, rail, page host, status bar, logs |
| `g4dialogs.py` | The isotope, element, material, volume and layer dialogs both programs use |
| `launcher.py` | What both double-click launchers do: no console, errors in a dialog and in error_log.txt |
| `theme.py` | Palette, fonts and widget styling - warm paper, five accent hues |
| `g4activation.py` | Activation physics and nuclear data table |
| `g4spectrum.py` | HPGe detector response and spectrum synthesis |
| `g4hpge.py` | Generates the Geant4 detector-response project |
| `g4sweep.py` | Runs sweeps, builds response matrix and nuclide library |
| `g4nuclide.py` | Generates the whole-decay Geant4 project |
| `make_response.py` | CLI: generate, build, test, sweep |
| `g4preview.py` | Live geometry cross-section preview |
| `g4viz.py` | The figures a run makes of itself, and the checked colour ramps under them (no dependencies, runs headless) |
| `g4viewui.py` | Those figures live in the window: mesh fields, profiles, carpets, how the run went |
| `g4vtk.py` | Mesh fields as `.vtu`/`.pvd` for ParaView, profiles and signals as CSV |
| `g4report.py` | A run as one self-contained HTML file |
| `g4gen.py` | Project/code generator (importable, no GUI dependency) |
| `g4build.py` | Geant4 detection, environment setup, build/run engine |
| `g4molecule.py` | Molecules, isotopes, mixtures and ready-made materials |
| `g4props.py` | Where the constants come from, and how well each one is known |
| `properties/` | Your own property data, loaded at start-up and outranking the built-in table |
| `g4mesh.py` | STL/OBJ/PLY meshes: reading, measuring, checking, splitting |
| `g4motion.py` | Bodies that move: formulas in time or in what the model computes |
| `g4engine.py` | External codes as participants: adapters, usage modes, the JSON protocol |
| `g4native.py` | The five solvers driven directly, and the isolated worker they run in |
| `g4domain.py` | Domains sharing one state vector, and the model they assemble into |
| `g4mech.py` | Thermal stress, creep, fatigue and a crack growing |
| `g4matter.py` | Corrosion, combustion, melting, transformation, grain growth, gas release, ablation |
| `g4flow.py` | Flow networks, boiling margin, dispersion downwind, wakes between machines |
| `g4elec.py` | Joule heating, battery ageing, and whether the item is still in service |
| `g4life.py` | Dose response, excitable tissue, a population growing on a substrate |
| `g4nuc.py` | Decay heat, dose at a distance, and sources that follow a schedule |
| `g4compile.py` | A study, turned into a runnable graph with its couplings wired |
| `g4studytypes.py` | The sixteen kinds of question, each as a tree of runs |
| `g4qualify.py` | What an answer is worth: refinement ladders, observed order, Richardson extrapolation, the GCI band |
| `g4regions.py` | Geometry volumes as regions, and their coupled evolution |
| `g4field.py` | Geant4 transport reporting energy region by region |
| `g4system.py` | The solver: state, scheduling, integrators (rk45, ros2) |
| `g4blocks.py` | General-purpose model pieces the solver is built from |
| `g4physics.py` | Reaction parsing and standalone domain models |
| `g4live.py` | A whole-target Geant4 run as a single model block |
| `g4sysui.py` | The time-series plot, its time cursor and the colour ramp |
| `g4spatialpage.py` | The Molecules and Geometry panels, and their dialogs |
| `g4catalog.py` | What the app can be asked, written down as data |
| `g4study.py` | A study: goals, the model they imply, and the rule that gets there |
| `g4interview.py` | The System workspace: the guided flow and its dialogs |
| `g4llm.py` | Talking to a language model running on this machine |
| `g4autofill.py` | A description, turned into interview answers, checked against the catalog |
| `g4llmui.py` | The window you describe it in, and the proposal you approve |
| `tests/` | The regression tier - `python tests/run_all.py`; the checks that drive real solvers - `python tests/run_engines.py` |
| `scenarios/` | Twenty whole systems, worked end to end - `python scenarios/run_all.py` |
| `studies/` | The same twenty as study files you can open in the app and run |
| `retired/` | Code parked while unfinished, not imported by the app |
| `Multiphysics.pyw` | Double-click launcher for Multiphysics (no console window) |
| `Geant4Builder.pyw` | Double-click launcher for Radiation Tools (the name existing shortcuts point at) |
| `make_icon.py` | Regenerates `app_icon.ico` / `app_icon.png` |
| `create_shortcut.ps1` | Creates Desktop + Start Menu shortcuts |
| `install_geant4_windows.ps1` | Installs Geant4 itself |
| `build_exe.ps1` | Optional: packages each program as a standalone .exe via PyInstaller |

## Running without shortcuts

The app needs Python with tkinter, NumPy and SciPy for its integrators, and
scikit-fem for its finite-element backend:

```bash
pip install -r requirements.txt
python multiphysics.py     # opens Multiphysics, the system simulator
python app.py              # opens Radiation Tools, the Geant4 project and NAA workspace
```

## Notes

- The icon is an original design, not Geant4's official logo. Replace
  `app_icon.ico` with your own if you prefer.
- Every colour in the app comes from `theme.py`. The ground is a warm paper
  grey rather than a blue-black, on purpose: with a blue-tinted ground every
  label, seam and table leans the same way and the whole app reads as one
  colour. Five accents each carry one meaning - teal for what you press, moss
  for settled or measured, ochre for caution, brick for an error, plum for
  sensitive volumes and external codes - and they sit within a narrow contrast
  band, 5.4:1 to 6.9:1 on a card, so no one of them shouts over the others.
  Change the constants at the top of that file and the previews, plots and log
  panels follow.
- Generating into an existing project folder overwrites the generated files, so
  copy a project elsewhere before making hand edits you want to keep.
- "Stop when particle X is produced" forces single-threaded mode so the stop
  point is exact and reproducible.

## License

Geant4app is licensed under the Apache License, Version 2.0: see
[LICENSE](LICENSE) and [NOTICE](NOTICE).

The third-party programs and libraries it starts or imports (Geant4, OpenMC,
CalculiX, OpenFOAM, OpenCourant, gmsh, preCICE, Cantera, pycalphad, FMPy,
scikit-fem and others) keep their own licenses and are not distributed here;
[NOTICE](NOTICE) names each with its license. A bundled executable that
includes gmsh, which is licensed under the GPL, falls under the GPL.

Two sets of third-party files are held in this repository: the six FMU files,
which carry OpenModelica's run-time system and other code (see
[THIRD_PARTY_LICENSES](THIRD_PARTY_LICENSES)), and the conjugate heat case in
`examples/engines/cht`, adapted from a preCICE tutorial under the LGPL-3.0
(see its [NOTICE](examples/engines/cht/NOTICE)).

The FMU files hold MINPACK's code: This product includes software developed
by the University of Chicago, as Operator of Argonne National Laboratory.
