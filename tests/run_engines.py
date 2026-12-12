"""
Every check that drives a real solver, and the state each bridge is in.

    python tests/run_engines.py                    all of them
    python tests/run_engines.py --quick            leave out the ones that take many minutes
    python tests/run_engines.py --list             what would run, what each needs, and where
    python tests/run_engines.py openmc_carry coupled_burn        only those

`tests/run_all.py` is the regression tier. Where a tree has CalculiX at
tools/solvers/calculix/ccx_static.exe, some of its groups run it:
krusty_m5_p9_expansion and repeat's test_both_backends_count_it_alike by that
path, and others may through a connection file that names it. These
are the other half: each drives Cantera, pycalphad, CalculiX, OpenFOAM, OpenMC
or Geant4 for real, under the interpreter that has it, and a few exercise the
app's own numerics too slowly to belong in the regression tier. Nothing ran
them before this file. Stage 1's one regression - an OpenFOAM worker that could
no longer import the core - surfaced only because somebody ran one by hand.

**A check is skipped when what it needs is not here, and never failed for it.**
The decision is the app's own: each connection file a check drives is asked
`available()` by the adapter that will drive it, in the interpreter the check
runs under, so "is OpenMC here" has one answer rather than two. A check that
says of itself that it is not runnable here is skipped the same way.

**A check whose solver is here and which then fails is a failure**, reported
with the end of what it printed, and the runner exits nonzero.

`python tests/run_all.py --engines` runs this after the regression tier.
"""

import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

# (check, bridge, interpreter, needs, arguments, minutes it usually takes)
#
# `needs` is what has to be here for the check to mean anything:
#   ("module", name)              importable in that interpreter
#   ("connection", kind, path)    that adapter says the connection is available
#   ("geant4",)                   an installation g4build can find
#   ("mapper",)                   g4mapping can reach its mapper, preCICE
#
# "engines" is the solver venv in `.venv-engines`; "app" is the Python running
# this file. The minutes are this machine's and decide only what --quick drops.
CHECKS = [
    ("cantera_integration", "Cantera", "engines",
     [("module", "cantera")], [], 1),
    ("calphad_integration", "pycalphad", "engines",
     [("connection", "thermo", "examples/engines/calphad.json")], [], 2),
    ("calculix_integration", "CalculiX", "engines",
     [("connection", "fem", "examples/engines/calculix.json")], [], 1),
    ("calculix_field", "CalculiX", "engines",
     [("connection", "fem", "examples/engines/tube.json"), ("mapper",)], [], 1),
    ("meshed_heat", "meshfem", "app",
     [("module", "gmsh"),
      ("connection", "meshfem", "examples/engines/meshfem.json")], [], 1),
    # Stage 8, M1a: CalculiX's displacement as three components - two readers of one answer - and a free thermal
    # expansion of a body the app meshes itself, against u = alpha dT (x - x_A) at every node.
    ("free_expansion", "CalculiX", "app",
     [("module", "gmsh"),
      ("connection", "fem", "examples/engines/calculix.json"),
      ("connection", "meshfem", "examples/engines/meshfem.json")], [], 3),
    # Stage 8, M3-3/M3-4: heat through a meshed body over time on the app's clock - adiabatic exactness on KRUSTY's fuel,
    # a slab against its series at dt and dt/2, g4fem against CalculiX's own transient (its capacity identified first),
    # a lumped tetrahedron to 1e-9, and the stated 30 W loss carried exactly (m3/m3_3/MESHFEM_TRANSIENT_STATEMENT.md).
    ("meshfem_transient", "meshfem", "app",
     [("module", "gmsh"), ("module", "skfem"),
      ("connection", "meshfem", "examples/engines/meshfem.json")], [], 20),
    # Stage 8, M3-5: KRUSTY's fuel meshed with its eight heat-pipe slots cut, against g4regions' exact cut within
    # the circles' faceting bound, and its dimensions followed in the run - a transient g4fem call expanding with
    # CalculiX every k-th step (m3/m3_5/FOLLOW_CUT_FUEL_STATEMENT.md).
    ("follow_cut_fuel", "meshfem", "app",
     [("module", "gmsh"), ("module", "skfem"),
      ("connection", "meshfem", "examples/engines/meshfem.json")], [], 20),
    # Stage 8, M3-6: the cut fuel on ONE clock through the real doors - point kinetics publishing its power into a
    # transient g4fem engine (the shape of record, the stated loss, k(T) and c(T)), the ledger read twice, the volume
    # mean its Doppler term reads, one start, one stamp (m3/m3_6/ONE_CLOCK_ROW_STATEMENT.md).
    ("one_clock_cut_fuel", "meshfem", "app",
     [("module", "gmsh"), ("module", "skfem"),
      ("connection", "meshfem", "examples/engines/meshfem.json")], [], 5),
    # Stage 9, M1-2f: the free run's chain with OpenMC LIVE for 65 s - every 12 steps, its temperature one macro
    # step late, its Fuel cell at the followed dimensions, restarted from its last source, its mesh tally's shape
    # taken by meshfem times the kinetics' power; judged on arithmetic, the saved run reopened
    # (m1/m1_2/m1_2f/OPENMC_LIVE_ROW_STATEMENT.md).
    ("openmc_live_cut_fuel", "OpenMC", "engines",
     [("module", "h5py"), ("connection", "openmc", "examples/engines/krusty.json"),
      ("connection", "meshfem", "examples/engines/krusty/meshfem_free_run.json")], [], 10),
    # Stage 9, M1-3: the k-check smoke - M1-2f's row with a second live OpenMC use beside it, at named times,
    # producing k_live and its sigma, restarted, each call its own seed, its source's entropy said; judged on
    # arithmetic and record, k_0 on S4's reference (m1/m1_3/K_CHECK_SMOKE_STATEMENT.md). Its record is run direct;
    # this row runs it in the tier whole (M1-3h).
    ("k_checks_cut_fuel", "OpenMC", "engines",
     [("module", "h5py"), ("connection", "openmc", "examples/engines/krusty.json"),
      ("connection", "meshfem", "examples/engines/krusty/meshfem_free_run.json")], [], 6),
    ("fem_calculix", "meshfem", "app",
     [("module", "gmsh"), ("module", "skfem"),
      ("connection", "meshfem", "examples/engines/meshfem.json")], [], 1),
    ("fem_study", "meshfem", "app",
     [("module", "gmsh"), ("module", "skfem"),
      ("connection", "meshfem", "examples/engines/meshfem_fem.json")], [], 1),
    # Stage B5, P-5: an uncertainty study on the same pellet, its conductivity U(2, 4) over 128 trials, each trial
    # the reference solve scaled as 1/k on the same mesh, the mean and both tails against the exact distribution.
    # 7 minutes (LATER_ITEMS_PLAN_2 section 5, R-941): 397 s under the High performance scheme (10 Dec 22:26,
    # night_i5_2.txt), over its stated 5, so rounded up; it leaves --quick. Earlier tiers: 305 to 436 s, schemes unprinted.
    ("uncertainty_fem", "meshfem", "app",
     [("module", "gmsh"), ("module", "skfem"),
      ("connection", "meshfem", "examples/engines/meshfem_fem.json")], [], 7),
    # Stage 6: a part from a STEP file, named faces, both backends.
    ("cad_part", "meshfem", "app",
     [("module", "gmsh"), ("module", "skfem"),
      ("connection", "meshfem", "examples/engines/bracket_meshfem.json")], [], 1),
    # Two bodies of one CAD file, the face they share inside one solve.
    ("cad_assembly", "meshfem", "app",
     [("module", "gmsh"), ("module", "skfem"),
      ("connection", "meshfem", "examples/engines/wall_meshfem.json")], [], 1),
    # Stage 6b, M3c: a part described once and placed by a rule - the tube
    # bank, and three instances fragmented with a plate. Asked through the
    # tube part's own connection: the bank's states no boundary, since its
    # nine pairs are the study's (Gate's C4), and a connection is asked here
    # alone - so it could never answer. The same part and the same backend;
    # the check asks the bank's own study again before it runs CalculiX.
    ("tube_bank", "meshfem", "app",
     [("module", "gmsh"), ("module", "skfem"),
      ("connection", "meshfem", "examples/engines/tube_part_meshfem.json")], [], 2),
    # Stage 7, milestone 2: where, how much and how long, asked of CalculiX's
    # tube at two element sizes and of meshfem's slab at two ramp rates, each
    # against a closed form; and converge on the pellet's mesh size.
    ("field_questions", "CalculiX", "engines",
     [("connection", "fem", "examples/engines/tube.json"), ("module", "gmsh"),
      ("module", "skfem"),
      ("connection", "meshfem", "examples/engines/slab_meshfem.json")], [], 4),
    # The wire's arrays' file read by readers not ours: VTK's own reader in
    # `.venv-vtk` (git-ignored, beside .venv-engines; or G4_VTK_PYTHON) and
    # WSL's HDF5 1.10 (G4_WSL_DISTRIBUTION). Each part skips by name, inside
    # the check, where its reader is not on the machine; with neither the
    # row is SKIP, never PASS (stage 7, milestone 3, and its review's K3).
    ("wire_container", "the wire", "app", [("module", "h5py")], [], 1),
    ("openfoam_couette", "OpenFOAM", "engines",
     [("connection", "cfd", "examples/engines/couette.json")], [], 3),
    ("coupled_openfoam", "OpenFOAM", "engines",
     [("connection", "cfd", "examples/engines/couette.json")], [], 3),
    # Stage 7b, M2: two OpenFOAM participants coupled by preCICE, the saved
    # study run through the app to its steady end and the fluid alone, each
    # against Vynnycky et al. 1998 (Fig. 8(a), Table 1, Fig. 12(a), eq. 91).
    ("cht_published", "OpenFOAM", "app",
     [("connection", "cfd", "examples/engines/cht.json")], [], 65),
    ("openmc_api", "OpenMC", "engines",
     [("module", "openmc")], [], 1),
    ("openmc_transport", "OpenMC", "engines",
     [("connection", "openmc", "examples/engines/openmc_wsl.json")], [], 3),
    ("openmc_criticality", "OpenMC", "engines",
     [("connection", "openmc", "examples/engines/godiva.json"),
      ("connection", "openmc", "examples/engines/pincell.json")], [], 10),
    # Stage 8, M1b: Godiva built from the app's own sphere against its hand-written model, k within n sigma.
    ("openmc_app", "OpenMC", "engines",
     [("connection", "openmc", "examples/engines/godiva.json")], [], 6),
    # Stage 8, M1's review 33 (AI1): a body in its mother's bore is one cell's alone - OpenMC's own overlap check on
    # three built models, and an HEU rod nested in a can's bore against the same rod unnested, k within n sigma.
    ("openmc_app_bores", "OpenMC", "engines",
     [("connection", "openmc", "examples/engines/openmc_wsl.json")], [], 3),
    # Stage 8, M2-6 (d): beta_eff and the generation time computed by OpenMC for Godiva built from the app's sphere -
    # the iterated fission probability method against 1 - k_prompt / k, within n sigma, each sigma under its bound.
    ("openmc_kinetics", "OpenMC", "engines",
     [("connection", "openmc", "examples/engines/godiva.json")], [], 15),
    # Stage 8, M3-1: the same Godiva asked for its kinetics constants by delayed group - the six beta_i summed against
    # the ungrouped beta_eff, each decay constant between the library's U-235 and U-238 own, and the inhour pin on them
    # (m3/m3_1/OPENMC_KINETICS_GROUPS_STATEMENT.md).
    ("openmc_kinetics_groups", "OpenMC", "engines",
     [("connection", "openmc", "examples/engines/godiva.json")], [], 15),
    # Stage 8, M2-6 (b): eight pipes cut out of a bored fuel cylinder - OpenMC's own overlap check, and its stochastic
    # volume of the fuel's cell against the app's exact cut, with the uncut annulus as the negative control.
    ("openmc_app_cuts", "OpenMC", "engines",
     [("connection", "openmc", "examples/engines/openmc_wsl.json")], [], 3),
    # Stage 8, M1c: Godiva expanded freely by CalculiX, its radius and density followed with its mass kept, and OpenMC's k
    # on the followed sphere against the closed form's - with the unexpanded sphere as the negative control.
    ("follow", "OpenMC", "engines",
     [("module", "gmsh"), ("connection", "openmc", "examples/engines/godiva.json"),
      ("connection", "meshfem", "examples/engines/meshfem.json")], [], 8),
    ("openmc_depletion", "OpenMC", "engines",
     [("connection", "openmc", "examples/engines/decay.json"),
      ("connection", "openmc", "examples/engines/pincell_burn.json")], [], 10),
    ("openmc_profile", "OpenMC", "engines",
     [("connection", "openmc", "examples/engines/axial.json")], [], 3),
    ("openmc_carry", "OpenMC", "engines",
     [("connection", "openmc", "examples/engines/decay_carry.json")], [], 3),
    ("openmc_fields", "OpenMC", "engines",
     [("connection", "openmc", "examples/engines/pin_mesh.json"),
      ("connection", "openmc", "examples/engines/axial.json"),
      ("connection", "openmc", "examples/engines/segmented.json"),
      ("connection", "meshfem", "examples/engines/pin_meshfem.json"),
      ("module", "gmsh")], [], 6),
    # Stage 6b: OpenMC's own volume of a body's cells against the body.
    ("two_descriptions", "OpenMC", "engines",
     [("connection", "openmc", "examples/engines/segmented.json")], [], 4),
    ("coupled_transport", "OpenMC", "engines",
     [("connection", "openmc", "examples/engines/segmented.json")], [], 4),
    ("coupled_burn", "OpenMC", "engines",
     [("connection", "openmc", "examples/engines/pincell_burn_coupled.json")],
     [], 5),
    ("mesh_exchange", "preCICE", "engines",
     [("connection", "openmc", "examples/engines/pin_mesh.json"),
      ("connection", "meshfem", "examples/engines/pin_meshfem.json"),
      ("module", "gmsh"), ("mapper",)], [], 6),
    # Study 28, run through the app's own code, so the app's interpreter.
    ("coupled_study", "OpenMC", "app",
     [("connection", "openmc", "examples/engines/pin_loop.json"),
      ("connection", "meshfem", "examples/engines/pin_loop_meshfem.json"),
      ("module", "gmsh"), ("module", "skfem"), ("mapper",)], [], 12),
    # Stage B5, P-7: study 29, the same pin as an uncertainty study (its power and its conductivity, 32 trials);
    # OpenMC's own error beside the spread, and every trial's first transport run the reference's per neutron.
    ("uncertainty_coupled", "OpenMC", "app",
     [("connection", "openmc", "examples/engines/pin_loop.json"),
      ("connection", "meshfem", "examples/engines/pin_loop_meshfem.json"),
      ("module", "gmsh"), ("module", "skfem"), ("mapper",)], [], 43),
    # Stage 7b, M1a: study 28 saved and read back bit for bit, and VTK's own
    # reader opening its fields file (skipped by name where VTK is absent).
    ("saved_run", "OpenMC", "app",
     [("connection", "openmc", "examples/engines/pin_loop.json"),
      ("connection", "meshfem", "examples/engines/pin_loop_meshfem.json"),
      ("module", "gmsh"), ("module", "skfem"), ("module", "h5py"), ("mapper",)], [], 4),
    # Stage 7b, M3: a loop that circulates because one leg is hot, from an FMU (FMPy in the engines' venv):
    # closed form (B), rollback, purity, in-process against the worker, the IF97 water case refused.
    ("natural_loop", "FMPy", "engines", [("module", "fmpy")], [], 4),
    ("geant4_transport", "Geant4", "app",
     [("geant4",)], ["tests/transport_validation"], 10),
    ("cooled_component", "app numerics", "app", [], [], 1),
    ("stateful_restart", "app numerics", "app", [], [], 1),
    ("qualified_studies", "app numerics", "app", [], ["--no-solvers"], 6),
    # The same sweep over the shipped studies that name external solvers.
    ("qualified_coupled", "OpenMC", "app",
     [("connection", "openmc", "examples/engines/pin_loop.json"),
      ("connection", "meshfem", "examples/engines/pin_loop_meshfem.json"),
      ("module", "gmsh"), ("module", "skfem"), ("mapper",)], [], 30),
    ("manufactured", "app numerics", "app", [], [], 10),
    ("qualified", "app numerics", "app", [], [], 20),
    # Stage 10, piece 1: the pinned OpenCourant build runs its own smoke test, judged by its own QA rule;
    # skipped where OPENCOURANT_PATH names no build (the check's red 1, Gate's R-780).
    ("opencourant_smoke", "OpenCourant", "app", [], [], 1),
    # Stage 10, piece 2: the OpenCourant bridge on an elastic plate against the simply supported plate's own answer
    # (S10B_PLAN_6, Gate's R-820 to R-827); skipped where OPENCOURANT_PATH names no build (the check's red 2).
    ("opencourant_plate", "OpenCourant", "app", [], [], 9),       # the check whole took 491 s (9 Dec)
    # Stage 10, piece 3: two elastic bars meeting end to end against Goldsmith's one-dimensional answer, and a run
    # stopped and restarted against the run whole (S10B_PLAN_7, Gate's R-851 to R-858); skipped where
    # OPENCOURANT_PATH names no build (the check's red 2).
    ("opencourant_contact", "OpenCourant", "app", [], [], 2),
    # Stage 10, piece 4: the engine's output read as configurations, two bricks deleted by /DEL/BRICK at the stop,
    # the converter as a second reading (S10B_PLAN_8, Gate's R-922 to R-933); skipped where OPENCOURANT_PATH names
    # no build (the check's red 2).
    ("opencourant_topology", "OpenCourant", "app", [], [], 2),
    # Stage 10, piece 5: one brick of candidate 1's alloy as LAW131 with /FAIL/COCKCROFT pulled to failure: the
    # starter's echo, Eq. (2) whole, Eq. (3), W against C0 (S10B_PLAN_9, its ERRATUM_1, Gate's R-952 to R-964);
    # skipped where OPENCOURANT_PATH names no build (the check's red 2). Minutes estimated, not yet measured.
    ("opencourant_failure", "OpenCourant", "app", [], [], 2),
    # Stage 10, piece 5: candidate 1's slit plate (S10B_PLAN_11, its ERRATUM_1; Gate's R-1029, amending R-1022): the
    # self-test only, no solver (the quarter meshed and cut at the three sizes, the load table, the deck). The plate
    # itself is a record run, one size a script, until Gate rules on a 1.5 mm row after its time (R-1017 (f)).
    ("opencourant_slit_plate", "OpenCourant", "app", [], ["--self-test"], 1),
    # Stage 7b, M1a, last: the requests the checks above wrote, replayed
    # through each real solve with every body read recorded - a read no
    # adapter declares fails (Gate's ruling on the engine rows).
    ("engine_body_reads", "the workers", "app", [], [], 10),
]

# What --quick leaves out: anything that usually takes longer than this.
QUICK_MINUTES = 5

# A check that decides for itself it cannot run here ends with one of these.
NOT_HERE = ("not runnable here", "UNAVAILABLE")

# Run inside the interpreter a check will use, so the answer is that
# interpreter's and not this one's.
PROBE = r'''
import importlib.util
import json
import os
import sys

root = sys.argv[1]
sys.path.insert(0, root)
os.chdir(root)
answers = []
for need in json.loads(sys.argv[2]):
    try:
        if need[0] == "module":
            found = importlib.util.find_spec(need[1]) is not None
            answers.append([found, "" if found else
                            f"{need[1]} is not installed in {sys.executable}"])
        elif need[0] == "connection":
            import g4engine
            adapter = g4engine.make_adapter(
                need[1], "probe", {"config": os.path.join(root, need[2])})
            usable, why = adapter.available()
            answers.append([bool(usable), why or ""])
        elif need[0] == "geant4":
            import g4build
            try:
                found = g4build.find_geant4_cmake_dir()
            except Exception as error:
                found, why = None, str(error)
            else:
                why = "no Geant4 installation was found"
            answers.append([bool(found), "" if found else why])
        elif need[0] == "mapper":
            import g4mapping
            usable, why = g4mapping.available()
            answers.append([bool(usable), why or ""])
        else:
            answers.append([False, f"unknown need {need!r}"])
    except Exception as error:
        answers.append([False, f"{type(error).__name__}: {error}"])
print(json.dumps(answers))
'''


class Outcome:
    """What happened to one check."""

    def __init__(self, check, bridge, status, why="", seconds=0.0):
        self.check = check
        self.bridge = bridge
        self.status = status            # PASS, SKIP or FAIL
        self.why = why
        self.seconds = seconds

    def headline(self):
        lines = [line for line in self.why.splitlines() if line.strip()]
        return lines[0].strip()[:110] if lines else ""


def interpreters():
    """{"app": this Python, "engines": the solver venv's Python, or None}."""
    found = {"app": sys.executable, "engines": None}
    for candidate in (os.path.join(ROOT, ".venv-engines", "Scripts", "python.exe"),
                      os.path.join(ROOT, ".venv-engines", "bin", "python")):
        if os.path.exists(candidate):
            found["engines"] = candidate
            break
    return found


def _environment():
    env = dict(os.environ)
    paths = [ROOT, HERE] + ([env["PYTHONPATH"]] if env.get("PYTHONPATH") else [])
    env["PYTHONPATH"] = os.pathsep.join(paths)
    env["PYTHONIOENCODING"] = "utf-8"
    return env


_probed = {}


def probe(python, need):
    """(usable, why) for one need, asked once per interpreter per run."""
    key = (python, json.dumps(need))
    if key in _probed:
        return _probed[key]
    try:
        done = subprocess.run([python, "-c", PROBE, ROOT, json.dumps([need])],
                              cwd=ROOT, env=_environment(), capture_output=True,
                              text=True, encoding="utf-8", errors="replace",
                              timeout=300)
        lines = (done.stdout or "").strip().splitlines()
        if done.returncode == 0 and lines:
            usable, why = json.loads(lines[-1])[0]
        else:
            usable, why = False, ((done.stderr or done.stdout or "").strip()[-300:]
                                  or "the probe printed nothing")
    except Exception as error:
        usable, why = False, f"{type(error).__name__}: {error}"
    _probed[key] = (bool(usable), why)
    return _probed[key]


def run_script(check, bridge, python, script, needs, arguments, minutes):
    """One check: ask for everything it needs, and run it only if all is here."""
    for need in needs:
        usable, why = probe(python, need)
        if not usable:
            return Outcome(check, bridge, "SKIP",
                           why or f"{' '.join(map(str, need))} is not here")
    limit = max(600.0, minutes * 60.0 * 3.0)
    started = time.time()
    try:
        done = subprocess.run([python, script] + list(arguments), cwd=ROOT,
                              env=_environment(), capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=limit)
    except subprocess.TimeoutExpired:
        return Outcome(check, bridge, "FAIL",
                       f"did not finish within {limit / 60:.0f} minutes",
                       time.time() - started)
    seconds = time.time() - started
    output = (done.stdout or "") + (done.stderr or "")
    lines = [line for line in output.splitlines() if line.strip()]
    if done.returncode == 0:
        passed = [line for line in lines if line.startswith("PASS")]
        return Outcome(check, bridge, "PASS",
                       (passed or lines or [""])[-1].strip(), seconds)
    for line in reversed(lines):
        if any(marker in line for marker in NOT_HERE):
            return Outcome(check, bridge, "SKIP", line.strip(), seconds)
    return Outcome(check, bridge, "FAIL", "\n".join(lines[-8:]), seconds)


def run_entry(entry, pythons):
    check, bridge, which, needs, arguments, minutes = entry
    python = pythons.get(which)
    if python is None:
        return Outcome(check, bridge, "SKIP",
                       "there is no solver interpreter in .venv-engines, which "
                       "is where the engine Python packages are installed")
    return run_script(check, bridge, python,
                      os.path.join(HERE, f"check_{check}.py"), needs, arguments,
                      minutes)


def by_bridge(outcomes):
    """{bridge: (state, {"PASS": n, "SKIP": n, "FAIL": n})}, in first-seen order."""
    counts = {}
    for outcome in outcomes:
        counts.setdefault(outcome.bridge, {"PASS": 0, "SKIP": 0, "FAIL": 0})
        counts[outcome.bridge][outcome.status] += 1
    states = {}
    for bridge, tally in counts.items():
        if tally["FAIL"]:
            state = "FAIL"
        elif tally["PASS"] and tally["SKIP"]:
            state = "PARTIAL"
        elif tally["PASS"]:
            state = "PASS"
        else:
            state = "SKIP"
        states[bridge] = (state, tally)
    return states


def refused(argv):
    """Why these arguments are not run, or "": a flag it does not take, or a
    check it does not have - refused by name, never ignored (stage 7b, M2).
    Asked by run_all.py before its own groups run, where it hands the rest on
    (M2's review 1, Z1)."""
    argv = list(argv)
    flags = sorted({a for a in argv if a.startswith("--")} - {"--quick", "--list"})
    if flags:
        return "run_engines.py takes --quick and --list, and not " + ", ".join(flags)
    known = {entry[0] for entry in CHECKS}
    unknown = sorted({a for a in argv if not a.startswith("--")} - known)
    if unknown:
        return "no such check: " + ", ".join(unknown) + ". Known: " + ", ".join(sorted(known))
    return ""


def main(argv=()):
    argv = list(argv)
    quick, listing = "--quick" in argv, "--list" in argv
    why = refused(argv)
    if why:
        print(why)
        return 2
    wanted = [a for a in argv if not a.startswith("--")]
    chosen = [entry for entry in CHECKS
              if (not wanted or entry[0] in wanted)
              and not (quick and not wanted and entry[5] > QUICK_MINUTES)]
    pythons = interpreters()
    # When this tier began: the last check replays the requests written since.
    os.environ.setdefault("G4_TIER_STARTED", repr(time.time()))

    if listing:
        for check, bridge, which, needs, arguments, minutes in chosen:
            asked = "; ".join(" ".join(str(part) for part in need)
                              for need in needs) or "nothing beyond the app"
            where = pythons.get(which) or "(no solver interpreter here)"
            print(f"{check:<22} {bridge:<13} ~{minutes:>2} min  {where}")
            print(f"{'':<22} needs {asked}")
        return 0

    print("=" * 78)
    print("Solver checks - skipped only when what they need is not here")
    print("=" * 78)
    outcomes = []
    for entry in chosen:
        print(f"{entry[0]:<22} {entry[1]:<13} ", end="", flush=True)
        outcome = run_entry(entry, pythons)
        outcomes.append(outcome)
        print(f"{outcome.status:<5} {outcome.seconds:6.0f} s  {outcome.headline()}",
              flush=True)
        if outcome.status == "FAIL":
            for line in outcome.why.splitlines():
                print(f"{'':<8}| {line}")

    print()
    print("By bridge:")
    for bridge, (state, tally) in by_bridge(outcomes).items():
        print(f"   {bridge:<13} {state:<8} {tally['PASS']} passed, "
              f"{tally['SKIP']} skipped, {tally['FAIL']} failed")
    left_out = [entry[0] for entry in CHECKS if entry not in chosen]
    if left_out:
        print("   not run this time: " + ", ".join(left_out))
    passed = sum(1 for o in outcomes if o.status == "PASS")
    skipped = sum(1 for o in outcomes if o.status == "SKIP")
    failed = sum(1 for o in outcomes if o.status == "FAIL")
    print()
    print(f"ENGINES: {passed} passed, {skipped} skipped, {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
