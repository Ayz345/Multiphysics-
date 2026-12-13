"""
Run every check in this folder and say plainly whether it passed.

    python tests/run_all.py

These are not unit tests. Each one is a scenario the app is supposed to get
right, and most of them exist because they caught something: the equivalence
check caught a defect model reimplemented from memory and off by nine times,
the cadence check caught a feedback loop that had been silently frozen by a
snapshot overwriting a live input, and the resolution check is what says
whether a change to the coupling made anything better.

They print numbers rather than asserting where the number is the point - a
regression here is usually a value drifting, not an exception.

None of these drives a real solver. The checks that do - `check_*.py`, for
Cantera, pycalphad, CalculiX, OpenFOAM, OpenMC and Geant4 - are the second tier:

    python tests/run_engines.py         on their own
    python tests/run_all.py --engines   after this tier
"""

import io
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

CHECKS = [
    ("method_contracts", "engine adoption, lifecycle and thermal-stack conservation", None),
    ("backend_connections", "GUI runtime and boundary values reach the backend", None),
    ("native_engines", "native solver formats, units and failure contracts", None),
    ("numerical_accuracy", "analytical solutions, pulse energy and engine exchange", None),
    ("domain_accuracy", "live state, reactivity and deposited energy", None),
    ("transport_contract", "transport contracts, generation and invalid-result rejection", None),
    ("uncertainty_accuracy", "ensemble coverage and quantitative statistics", None),
    ("sobol", "shares of the variance, alone and with interactions, against a closed form", None),
    ("equiv", "domains reproduce the old monolith exactly",
     "EQUIVALENT"),
    ("cadence", "engines step at macro boundaries, domains every substep", None),
    ("resolution", "the surrogate buys resolution at the same engine cost", None),
    ("engine_feedback", "a foreign program in a closed loop", None),
    ("engine_chain", "one engine feeding another, neither aware", None),
    ("implicit_coupling", "two engines that each need the other's answer", None),
    ("fields", "a body that is not one number, exchanged without loss", None),
    ("engine_state", "an engine that continues from where it left off", None),
    ("stateful_coupling",
     "an inventory inside a step that may be attempted more than once", None),
    ("physical_contract", "units and shapes that used to be quietly ambiguous", None),
    ("thermal_geometry", "a stack that knows what shape the body is", None),
    ("volmesh", "a volume mesh, and named faces, from the app's own geometry", None),
    ("thermomechanics",
     "a heated, cooled component that deforms while the balance holds", None),
    ("local_chemistry",
     "reactions where the body is hot, and the heat they leave there", None),
    ("local_composition",
     "where each substance is inside a body, and what that changes", None),
    ("contact",
     "what happens after two surfaces meet, and what it changes", None),
    ("qualify",
     "whether an answer is the physics or the mesh, and what it is worth", None),
    ("conservation",
     "whether every accepted step accounted for what it was given", None),
    ("sparse_jacobian",
     "a Jacobian from the model's own structure, and nothing lost by it",
     "STRUCTURE HOLDS"),
    ("typed_ports",
     "a port that says what shape it carries, and a wire that will not guess",
     "PROFILES TRAVEL WHOLE"),
    ("mesh_fields",
     "values on a mesh, carried between meshes only by a mapping named on the wire",
     "MESH FIELDS CARRY THE WATT"),
    ("wire",
     "a mesh to an engine's worker and back in its own file, a wrong one refused",
     "A MESH ON THE WIRE TRAVELS IN ITS OWN FILE, AND A WRONG ONE IS REFUSED"),
    ("reductions",
     "a bridge hands back the field, and the study names which number of it",
     "ONE NUMBER, NAMED"),
    ("fem_backend",
     "one finite-element backend under three domains, and the same code in 3-D",
     "ONE ASSEMBLY, ANY DIMENSION"),
    ("cad_parts",
     "a part from a CAD file, and names on its faces that outlive a mesh",
     "A NAME OUTLIVES THE MESH"),
    ("cad_gui",
     "importing a part and naming its faces in the app, by list or by pointing",
     "A FACE IS NAMED FROM THE LIST OR BY POINTING"),
    ("cad_assembly",
     "several bodies in one file, and the faces they share",
     "THE FACE TWO BODIES SHARE IS ONE FACE"),
    ("explicit_shapes",
     "every shape travels on a wire: the side channel is retired",
     "EVERY SHAPE ON A WIRE"),
    ("coupling_loop",
     "what the first coupled study found in the coupling loop itself",
     "THE LOOP ITERATES WHAT IT HANDS ON"),
    ("coupled_study",
     "the first shipped coupled study, as far as it can be checked with no solver",
     "THE COUPLED STUDY RUNS AS SAVED"),
    ("reopen",
     "a saved study reopens as the study that was saved, by every door",
     "A SAVED STUDY REOPENS AS SAVED"),
    ("reopen_sweep",
     "every shipped study and example reopens as saved, and the sweep that says so can fail",
     "EVERY FILE REOPENS AS SAVED, AND THE SWEEP CAN FAIL"),
    ("go_back",
     "what the resolver adopts, the compiler takes: it goes back on what cannot fit",
     "THE RESOLVER GOES BACK ON WHAT THE COMPILER REFUSES"),
    ("field_goals",
     "a goal on a field reaches what can answer it, or asks what would",
     "A GOAL ON A FIELD REACHES WHAT CAN ANSWER IT, OR ASKS"),
    ("field_questions",
     "where, how much and how long, asked of a field - one copy of each",
     "WHERE, HOW MUCH AND HOW LONG, ASKED OF A FIELD"),
    ("review_stage6b",
     "a stress from what a door seeds is the stress of nothing stated; the rest is listed",
     "WHAT EVERY DOOR SEEDS IS WHAT NOTHING STATED IS, OR IT IS LISTED"),
    ("seeded_defaults",
     "what every door seeds is what nothing stated is, wherever the catalogue says so",
     "WHAT EVERY DOOR SEEDS IS WHAT NOTHING STATED IS, EVERYWHERE"),
    ("two_descriptions",
     "a mesh and a transport model of one body, each measured against the geometry",
     "ONE BODY, TWO DESCRIPTIONS, MEASURED AGAINST EACH OTHER"),
    ("placement",
     "the bodies a geometry holds, read as written or as placed",
     "EVERY READER READS THE BODIES AS WRITTEN OR AS PLACED"),
    ("repeat",
     "a body described once and placed by a rule, named by its instances",
     "A BODY DESCRIBED ONCE IS PLACED BY ITS RULE AND NAMED BY ITS INSTANCES"),
    ("visuals",
     "what a run draws of itself, and the files it writes for other tools",
     "THE PICTURES ARE THE DATA"),
    ("engine_runner",
     "the solver checks are skipped only when what they need is not here",
     "THE RUNNER SKIPS ONLY WHAT IS NOT HERE"),
    ("front_door", "each program opens on its own work, and says what it is",
     "THE FRONT DOOR IS THE APP"),
    ("two_programs",
     "neither program imports the other's modules at module level",
     "NEITHER PROGRAM DRAGS THE OTHER IN"),
    ("custom_materials", "a material's name is kept, carried and guarded, on both surfaces",
     "A MATERIAL'S NAME IS KEPT, CARRIED AND GUARDED"),
    ("formula", "how a chemical formula is read, and a stored one says when its reading moved",
     "A FORMULA READS AS RULED, AND A STORED ONE SAYS WHEN IT MOVED"),
    ("saved_substance", "a saved substance keeps what was measured, and what runs on estimates is said",
     "A SAVED SUBSTANCE KEEPS WHAT WAS MEASURED"),
    ("fmu", "a network model from another tool is admitted, or refused by name, and its worker lives for a run",
     "A NETWORK MODEL FROM ANOTHER TOOL IS ADMITTED, OR REFUSED BY NAME"),
    ("materials_catalog", "a material is defined once, kept in the person's catalog, and a study runs on its own copy",
     "A MATERIAL IS DEFINED ONCE, AND A STUDY RUNS ON ITS OWN COPY"),
    ("property_reads", "a property a method needs is known, stated, or refused at compile, and a default it computes on is said",
     "A PROPERTY A METHOD NEEDS IS KNOWN, STATED, OR REFUSED AT COMPILE"),
    ("given_is_said", "what a study gives and the app does not use is said, never dropped",
     "WHAT IS GIVEN AND NOT USED IS SAID"),
    ("model_beam", "a model's beam that is on is refused: a study's source is its engine use's",
     "A MODEL'S BEAM THAT IS ON IS REFUSED"),
    ("displacement_vector", "a displacement has three components, and a free expansion is held against rigid motion only",
     "A DISPLACEMENT HAS THREE COMPONENTS"),
    ("openmc_app", "an OpenMC model is built from the app's own bodies, or refused by name",
     "AN OPENMC MODEL IS BUILT FROM THE APP'S OWN BODIES"),
    ("transport_helper", "the transport check reads each nuclide where the library's xml says it is",
     "THE TRANSPORT CHECK READS EACH NUCLIDE WHERE THE LIBRARY'S XML SAYS"),
    ("cuts", "a body is cut out of the bodies it names, exactly, or refused by name",
     "A BODY IS CUT OUT OF THE BODIES IT NAMES"),
    ("follow", "a body's dimensions follow its displacement, and a rigid motion moves none",
     "A BODY'S DIMENSIONS FOLLOW ITS DISPLACEMENT"),
    ("krusty_example", "the KRUSTY example is the frozen model, and says where it comes from",
     "THE KRUSTY EXAMPLE IS THE FROZEN MODEL"),
    ("engine_where", "a use answers only where it says, whatever its bridge",
     "A USE ANSWERS ONLY WHERE IT SAYS"),
    ("stated_density", "a stated density is handed as stated; what moved is handed mass over volume",
     "A STATED DENSITY IS HANDED AS STATED"),
    ("live_cut", "a moved body is handed its cell's volume: its cut at the geometry it is handed",
     "A MOVED BODY IS HANDED ITS CELL'S VOLUME"),
    ("point_kinetics_groups", "point kinetics runs on the constants an engine hands it, balanced on them",
     "POINT KINETICS RUNS ON THE CONSTANTS IT IS HANDED"),
    ("meshfem_transient", "a meshed body heats over time on the app's clock, one implicit step per macro step",
     "A MESHED BODY HEATS OVER TIME ON THE APP'S CLOCK"),
    ("reactivity_feedback", "point kinetics reads route (C)'s feedback, its start its zero, refused outside its range",
     "POINT KINETICS READS ROUTE (C)'S FEEDBACK"),
    ("follow_in_the_run", "a body's dimensions follow in the run: cut where it is cut, one mesh, numbers on the one clock",
     "A BODY'S DIMENSIONS FOLLOW IN THE RUN"),
    ("free_run_parts", "the free run's parts: stated properties, the volume mean, the power port, the heat shape, the ledger, one start temperature",
     "THE FREE RUN'S PARTS"),
    ("krusty_free_run_parts", "the free run's driver and reader: one change a run, a scratch table no typed number, the bound read by the table, the probe by the basis",
     "THE FREE RUN'S DRIVER AND READER: THEIR PURE PARTS"),
    ("make_heat_shape", "the heat shape's precompute: its bins are the door's, its sigma rides the same map, the file is what the worker reads",
     "THE HEAT SHAPE'S PRECOMPUTE: ITS PURE PARTS"),
    ("driver_memory", "a run keeps no copy of a call's mesh for every sample: under half a MiB a call, traced",
     "A RUN KEEPS NO MESH PER SAMPLE"),
    ("engine_every", "a per_step engine is called every N steps as its use states, holds its answer, says when",
     "A PER_STEP ENGINE IS CALLED EVERY N STEPS, AS ITS USE STATES"),
    ("openmc_restart", "an OpenMC call restarts from the last call's source, by its file, its digest checked",
     "AN OPENMC CALL RESTARTS FROM THE LAST CALL'S SOURCE, BY ITS FILE"),
    ("openmc_followed", "OpenMC's cells take the followed dimensions, its block alone; the slots placed",
     "OPENMC'S CELLS TAKE THE FOLLOWED DIMENSIONS, ITS BLOCK ALONE"),
    ("lagged_wire", "a wire that says it is lagged hands the last answer one macro step late, the start's first",
     "A LAGGED WIRE HANDS THE LAST ANSWER, ONE MACRO STEP LATE"),
    ("live_shape", "meshfem's live shape is a shape times the kinetics' power, and never uniform when it is absent",
     "MESHFEM'S LIVE SHAPE IS A SHAPE, TIMES THE KINETICS' POWER"),
    ("openmc_mesh_built", "the live OpenMC's heating mesh is built over the body's own cell, its coverage said",
     "THE LIVE OPENMC'S HEATING MESH IS BUILT OVER THE BODY'S OWN CELL, AND ITS COVERAGE SAID"),
    ("live_shape_wired", "the live shape is wired: its number from the model, its shape from one engine's mesh",
     "THE LIVE SHAPE IS WIRED: ITS NUMBER FROM THE MODEL, ITS SHAPE FROM ONE ENGINE'S MESH"),
    ("composition_owner", "a body's composition is owned only by an engine whose carried state is its inventory",
     "A BODY'S COMPOSITION IS OWNED ONLY BY AN ENGINE WHOSE CARRIED STATE IS ITS INVENTORY"),
    ("openmc_followed_stack", "the followed fuel grows as S4 built it: its bottom held, what rests on its top carried or stretched",
     "THE FOLLOWED FUEL GROWS AS S4 BUILT IT: ITS BOTTOM HELD, WHAT RESTS ON ITS TOP CARRIED OR STRETCHED"),
    ("engine_at", "a per_step engine is called at the named times its use states, holding its answer between",
     "A PER_STEP ENGINE IS CALLED AT THE NAMED TIMES ITS USE STATES"),
    ("k_live", "k_live is its own quantity: recorded, with its sigma, and read by nothing",
     "K_LIVE IS ITS OWN QUANTITY: RECORDED, WITH ITS SIGMA, AND READ BY NOTHING"),
    ("k_check_rule", "the k check's rule: the block at the handed state, rho_live against it, k_0 against S4 ""first",
     "THE K CHECK'S RULE: THE BLOCK AT THE HANDED STATE, RHO_LIVE AGAINST IT, K_0 AGAINST S4 FIRST"),
    ("seed_per_call", "seed_per_call: each live call its own seed, said, a re-asked step keeping its own",
     "SEED_PER_CALL: EACH LIVE CALL ITS OWN SEED, SAID, A RE-ASKED STEP KEEPING ITS OWN"),
    ("source_entropy", "source_entropy: each call says its source's convergence, by a stated rule, and its ""sampling",
     "SOURCE_ENTROPY: EACH CALL SAYS ITS SOURCE'S CONVERGENCE, BY A STATED RULE, AND ITS SAMPLING"),
    ("two_cadences", "two cadences: each engine's answered_at its own record, read by nothing",
     "TWO CADENCES: EACH ENGINE'S ANSWERED_AT ITS OWN RECORD, READ BY NOTHING"),
    ("krusty_live_run", "the live run: R01 with the shape live and the k checks, its reader; R01 untouched",
     "THE LIVE RUN: R01 WITH THE SHAPE LIVE AND THE K CHECKS, ITS READER; R01 UNTOUCHED"),
    ("segmented_run", "the run of record in segments: each resumed from the last, stitched into the one run",
     "THE RUN OF RECORD IN SEGMENTS: EACH RESUMED FROM THE LAST, STITCHED INTO THE ONE RUN"),
    ("run_all_groups", "every test file in this folder is a run_all group, and every group has its file",
     "EVERY TEST FILE IS A RUN_ALL GROUP"),
    ("saved_run", "a run is written to disk and read back as it ran, and what it ran on is said",
     "A RUN IS SAVED AS IT RAN, AND WHAT IT RAN ON IS SAID"),
    ("engine_reads", "what an engine reads of a body is declared where it reads it",
     "WHAT AN ENGINE READS OF A BODY IS DECLARED WHERE IT READS IT"),
    ("remade_studies", "the shipped studies re-made on measured values say what each item of M0b makes true",
     "THE SHIPPED STUDIES, RE-MADE ON MEASURED VALUES"),
    ("mesh_verdict", "a mesh's verdict is kept by its content in one process, and a hit is the check",
     "A MESH'S VERDICT, KEPT BY ITS CONTENT IN ONE PROCESS"),
    ("goal_limit", "a goal is judged by your limit, else its material's, else the catalogue's - one reader",
     "THE LIMIT A GOAL IS JUDGED BY: YOURS, THE MATERIAL'S, THE CATALOGUE'S"),
    ("cht_participants", "two OpenFOAM participants: what they write is read as written, a failure named",
     "TWO PARTICIPANTS: WHAT THEY WRITE IS READ AS WRITTEN, AND A FAILURE IS NAMED"),
    ("read_meshes", "a mesh read back is consumed by Mesh.from_dict before anything else reads it",
     "A MESH READ BACK IS CONSUMED BY Mesh.from_dict BEFORE ANYTHING ELSE READS IT"),
    ("geant4_settings", "what Multiphysics hands Geant4 is set where the system is",
     "WHAT GEANT4 IS HANDED IS SET WHERE THE SYSTEM IS"),
    ("multiphysics_notes", "what the System flow says is kept where it can be read",
     "WHAT THE FLOW SAYS IS KEPT WHERE IT CAN BE READ"),
    ("response_curves", "NAA's measured detector response opens",
     "THE MEASURED RESPONSE IS SHOWN"),
    ("multiphysics_status", "Multiphysics' status bar says what the window holds",
     "THE STATUS SAYS WHAT THE WINDOW HOLDS"),
    ("geometry_preview_room", "the geometry panel's preview has room at every size the window can take",
     "THE PREVIEW HAS ROOM AT EVERY SIZE"),
    ("multiphysics_min_size", "Multiphysics cannot be made narrower than its widest step",
     "THE WINDOW HOLDS ITS WIDEST STEP"),
    ("body_panel", "a body is edited beside the 3-D view, and what fills it says where its numbers come from",
     "A BODY IS EDITED WHERE IT IS SEEN"),
    ("m1d_doors", "a run is saved, opened and compared from the window, and a goal states its limit",
     "A RUN IS SAVED, OPENED AND COMPARED, AND A GOAL STATES ITS LIMIT, FROM THE WINDOW"),
    ("substance_editor", "the substance editor shows what a formula was read as before Save",
     "WHAT A FORMULA READS AS IS SHOWN BEFORE IT IS SAVED"),
    ("m5b_materials", "a part is named first, and a material is defined once in your catalog",
     "A PART IS NAMED FIRST, AND A MATERIAL IS DEFINED ONCE"),
    ("outside", "the outside says what it sets for Geant4 and what it does not set for heat",
     "THE OUTSIDE SAYS WHAT IT SETS AND WHAT IT DOES NOT"),
    ("built_withdrawn", "a window is built withdrawn and only run() shows it",
     "A WINDOW IS SHOWN ONLY WHEN IT IS WHOLE"),
    ("joule_spatial",
     "current on a body's own cells, and the heat it leaves where it went", None),
    ("burn_power",
     "a burn told its power by the study, and nothing else", None),
    ("stage_notes_repairs", "energy, contact and restart regressions from the stage notes' audit", None),
    ("gmsh_path", "gmsh is started in one place, and this process's PATH is put back after it", None),
    ("quoted_in", "where a quote begins is read with its spaces, and nothing begins inside a number", None),
    ("stated_interface", "a stated face the heat methods would not cross is refused by name", None),
    ("contact_owner", "a contact is conducted once, and the ledger reads the flow the model applies", None),
    ("review_stage6",
     "what a review of stages 1 to 6 found still open, pinned shut", None),
    ("review_findings", "the defects a review found, each pinned so it stays fixed", None),
    ("review_stage5",
     "what a review of stages 1 to 5 found still open, pinned shut", None),
    ("excursion", "point kinetics follows a reactivity insertion", None),
    ("prompt", "a rod ramp resolved while transport runs rarely", None),
    ("coupling_fixes", "couplings that used to be silently missing", None),
    ("wrapped_blocks", "existing blocks reachable from a study", None),
    ("study_types", "a study is a tree of runs, not one run", None),
    ("new_domains", "every domain added in the build-out moves", "ALL MOVED"),
    ("gui_path", "what a person can set, not just a script",
     "ALL SETTABLE"),
    ("study_files", "every study file opens, keeps everything, and runs",
     "ALL OPEN AND RUN"),
    ("example_studies", "every engine example opens and compiles from the app",
     "ALL WIRED"),
    ("autofill", "a language model proposes; nothing invented gets through",
     "NOTHING INVENTED SURVIVES"),
    ("model_autofill", "Qwen stages model creation and edits for review",
     "MODEL CHANGES STAY STAGED"),
    ("autofill_checks",
     "what autofill may answer for the user, and what it must leave asked - track L's "
     "checks (the stand-in servers' connection tracebacks on stderr are expected)",
     "checks, 0 failed"),
    # Stage 9, M5 and the core doors' files, each a group of its own (the four groups' (4))
    ("coupled_capacity", "a coupled thermal mass stored beside the fuel's own, and its refusals", None),
    ("edges_door", "chosen edges of one body, rounded or bevelled", None),
    ("krusty_fix_runs", "the KRUSTY driver's fix tables, composed", None),
    ("krusty_m5_p12_u8mo", "the fuel's expansion from Poston's U8Mo table", None),
    ("krusty_m5_p13_law_u8mo", "loss law b with the U8Mo expansion, composed", None),
    ("krusty_m5_p3_runs", "the KRUSTY driver's M5_P3_RUNS, composed", None),
    ("krusty_m5_p4_path", "a stated reactivity path in point kinetics", None),
    ("krusty_m5_p6_j5_main", "the reader's main on a run with a stated reactivity path; it holds from the tree "
     "the record smoke_R60_PATH was made by", None),
    ("krusty_m5_p8_law", "a loss stated by its law, G(T); it holds from the tree the record smoke_R60_LAW_TREE was "
     "made by", None),
    ("krusty_m5_p9_expansion", "the fuel's expansion as a table of mean coefficients; runs CalculiX's static solve "
     "four times where tools/solvers/calculix/ccx_static.exe is here", None),
    ("krusty_s9b_g4", "SC2_NODEBB_H4 against SC2_NODEBB, composed", None),
    ("krusty_s9b_g6", "SC2_NODEBB_T21000 against SC2_NODEBB, composed", None),
    ("krusty_s9b_k385", "SC2_NODEBB_K385 against SC2_NODEBB, composed", None),
    ("krusty_s9b_l25dh", "SC2_NODEBB25_DH_R4LO against SC2_NODEBB25 and SC2_NODEBB_DH_R4LO, composed", None),
    ("krusty_s9b_nodeb", "node B, the converters' lumped mass behind named faces", None),
    ("krusty_s9b_nodebb", "SC2_NODEBB, SC2_NODEB with the coupled mass split", None),
    ("krusty_s9b_nodebb25", "SC2_NODEBB25 against SC2_NODEBB, composed", None),
    ("krusty_s9b_pi", "the decay heat from the connection's own switch", None),
    ("krusty_s9b_refl", "SC2_REFL, a bounding reflector term, composed", None),
    ("krusty_sc2_run", "the KRUSTY driver's SC-2 entries and their smoke", None),
    ("krusty_t5_runs", "the KRUSTY driver's M4_T5_RUNS, composed", None),
    ("krusty_t6_runs", "the KRUSTY driver's M4_T6_RUNS, composed", None),
    ("mesh_error", "a body gmsh cannot fill is refused by its name", None),
    ("mesh_error_together", "bodies meshed together that gmsh cannot fill are refused by name", None),
    ("mesh_field_finite_once", "a mesh field's finiteness, tested once when it is made", None),
    ("profile_door", "a body drawn as a profile, pulled or turned", None),
    ("read_krusty_sc2", "the SC-2 reader, on synthetic runs and on the smoke where its record is here", None),
    ("sibling_contact", "sibling bodies whose faces touch share an area", None),
    # Stage 10, piece 4 (S10B_PLAN_8, Gate's R-922 to R-933): the engine's ANIM files read with their ids.
    ("opencourant_topology", "the engine's output read as configurations: ids, active cells, fragments, unavailable",
     "THE BODY'S TOPOLOGY IS CARRIED: IDS, ACTIVE CELLS, FRAGMENTS, AND A PROBE THAT SAYS UNAVAILABLE"),
    # Stage 10, piece 5 (S10B_PLAN_9 and its ERRATUM_1): plasticity and failure written.
    ("opencourant_failure", "LAW131, LAW128 and /FAIL/COCKCROFT written as the build reads them; old decks unmoved",
     "PLASTICITY AND FAILURE ARE WRITTEN AS THE BUILD READS THEM, AND THE OLD DECKS DO NOT MOVE"),
    # Stage 10, piece 5 (S10B_PLAN_11 and its ERRATUM_1): c1's slit plate, its self-test
    ("opencourant_slit_plate", "c1's slit plate meshed, cut and loaded at 1.5, 0.75 and 0.5 mm; no solver",
     "C1'S SLIT PLATE IS MESHED, CUT AND LOADED AS PLANNED, AT EACH SIZE"),
]


# Groups that write a path another group writes too, so never run beside one
# (stage 7: the parallel run was adopted after one serial run and one
# parallel run printed the same, and after measuring what each group writes).
ALONE = ()


def alone_groups(argv):
    """The groups `--alone=a,b` names to run after the pool, one at a time,
    beside the ones in `ALONE`, for that run only; and why it is refused, or
    "". Stage 10: the timing runs keep out of the pool the groups that judge
    by the clock or open a window, while `ALONE`, and every run that does not
    name it, stays as it was."""
    given = [a for a in argv if a.startswith("--alone=")]
    if not given:
        return set(), ""
    if len(given) > 1:
        return set(), "takes --alone= once, not %d times" % len(given)
    names = given[0].split("=", 1)[1].split(",")
    if not all(names):
        return set(), ("--alone= names its groups with a comma between each, and %r "
                       "has an empty name" % given[0])
    known = {name for name, _what, _expect in CHECKS}
    unknown = [name for name in names if name not in known]
    if unknown:
        return set(), "--alone= names no such group: " + ", ".join(unknown)
    return set(names), ""


# Each group's start and end, from the clock (stage B5's later item, Gate's
# R-848 and R-892): a hard line can then set a file's time beside the groups
# that ran at it. Filled by _run, read when the group's output is printed.
TIMES = {}


def _clock():
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime())


def _run(name, env):
    path = os.path.join(HERE, "test_%s.py" % name)
    if not os.path.exists(path):
        return None
    started, began = _clock(), time.time()
    done = subprocess.run([sys.executable, path], cwd=ROOT, env=env,
                          capture_output=True, text=True)
    TIMES[name] = (started, _clock(), time.time() - began)
    return done


def main(argv=()):
    """`--jobs=N` runs N groups at a time, the ones in `ALONE` after, one at a
    time, and those `--alone=a,b` names with them; what is printed is the
    same, in the same order, either way."""
    argv = list(argv)
    # An argument it does not take is refused by name, never ignored: an
    # ignored "--only <group>" ran every group, beside a hard line (stage 7b,
    # M2; Gate's ruling of 11 October 2026). With --engines the rest is the
    # solver tier's to read.
    unknown = [a for a in argv if not a.startswith("--jobs=")
               and not a.startswith("--alone=") and a != "--engines"]
    if unknown and "--engines" not in argv:
        print("run_all.py takes --jobs=N, --alone=<group>,<group> and --engines, and not "
              + ", ".join(repr(a) for a in unknown)
              + ": run one group as python tests/test_<group>.py")
        return 2
    if "--engines" in argv:
        # What is handed on is asked of the tier before any group runs: a
        # refusal after the whole regression tier would be the same slip
        # (M2's review 1, Z1).
        import run_engines
        why = run_engines.refused(unknown)
        if why:
            print("run_all.py --engines hands the solver tier " + ", ".join(
                repr(a) for a in unknown) + ", which it refuses: " + why)
            return 2
    alone, why = alone_groups(argv)
    if why:
        print("run_all.py " + why + "; nothing was run")
        return 2
    env = dict(os.environ)
    env["PYTHONPATH"] = ROOT + os.pathsep + env.get("PYTHONPATH", "")
    jobs = next((int(a.split("=", 1)[1]) for a in argv
                 if a.startswith("--jobs=")), 1)
    ran = {}
    if jobs > 1:
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(jobs) as pool:
            together = {name: pool.submit(_run, name, env)
                        for name, _what, _expect in CHECKS
                        if name not in ALONE and name not in alone}
            ran = {name: future.result() for name, future in together.items()}
    failures = []
    for name, what, expect in CHECKS:
        done = ran[name] if name in ran else _run(name, env)
        if done is None:
            failures.append((name, "test file is missing"))
            continue
        print("=" * 72)
        print("%s - %s" % (name, what))
        print("=" * 72)
        if name in TIMES:
            print("started %s, ended %s (%.0f s)" % TIMES[name])
        print(done.stdout.rstrip())
        if done.stderr:
            print(done.stderr.rstrip())
        if done.returncode != 0:
            failures.append((name, "it raised"))
        elif expect and expect not in done.stdout:
            failures.append((name, "expected %r in the output" % expect))
        print()

    print("=" * 72)
    if failures:
        for name, why in failures:
            print("FAILED  %-20s %s" % (name, why))
    else:
        print("all %d checks passed" % len(CHECKS))
    if "--engines" in argv:
        print()
        import run_engines
        engines = run_engines.main([a for a in argv if a != "--engines"
                                    and not a.startswith("--jobs=")
                                    and not a.startswith("--alone=")])
        if engines:
            return 1
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
