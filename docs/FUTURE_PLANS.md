# Future plans

This page describes directions the project may take next. They are plans, not
commitments: none has a date, and each would begin with an evaluation that may
end in "not adopted, and why". What has already been built and measured is in
[Process and results](PROCESS_AND_RESULTS.md).

The rule behind every direction below is the one the work so far has followed:
the app does not write solvers. When a piece of physics is wanted, the question
is "who computes it?", and the answer has to be an established external solver
behind a typed bridge that carries fields, not a correlation written into the
app. If no credible open solver exists for a physics, the app does not offer it,
and says so.

## 1. The KRUSTY case: what is still open

The flagship comparison - the KRUSTY heat-pipe microreactor's warm-critical
experiments and its nuclear system test - left named gaps, listed with their
numbers in [Process and results](PROCESS_AND_RESULTS.md#what-is-not-shown).
The directions that follow from them:

- **The heat-pipe loop itself.** The eight sodium heat pipes and the heat sink
  are modelled today as boundary faces of the fuel, and what moved the largest
  gap was a lumped heat-storage term, not a pipe model. Modelling the pipes and
  the sink as a thermal network loop, and plotting the loop's answer for one of
  the measured transients against the measured data with a stated validation
  uncertainty, is the open step.
- **What the comparison still leaves open.** The reflector's feedback has
  been run with one sign of its bound only, and the vacuum can's feedback
  needs the can's temperature, which no source held here gives. A thermocouple
  offset came out below the band the test's report gives; it could come from a
  finite conductance between the fuel and the pipes or from the thermocouples'
  contact, and the trial cannot tell which. The mesh has been checked on an earlier form
  of the model, not on the current one. Two other candidates have been answered
  as sensitivities, with no value chosen: the time law of the stop of active
  power removal at the heat sink, and the fuel's constant conductivity above the
  range of its property table, for which no openly published value was found.
  Each open item would be taken the way the answered ones were: one change of
  model form, run, and the result said beside the measurement, with no cause
  claimed until a run shows it.
- **Transport at every step.** OpenMC currently updates the heating shape at a
  fixed cadence of model time and the multiplication factor at named points. In
  the run of record, the reduced feedback agreed with the live k checks within
  their bounds. Running transport more often, where the cost allows, is a
  direction.
- **The experiment's own data.** The comparisons use values read off the
  published figures. The experiment's recorded data, if its holders can share
  it, would replace those reads.
- **The evaluated benchmark.** The ICSBEP evaluation of the KRUSTY experiments
  (HEU-MET-FAST-101) would replace the stated assumptions of the core model with
  an evaluated specification, if it can be obtained.

## 2. More physics, each behind a real solver

The aim is to simulate as much of engineering as can be simulated credibly, in
as much detail as the solvers allow. Breadth is counted as the number of physics
for which a real solver computes the answer behind a field-carrying bridge - not
as the number of methods in the catalogue.

A bridge would be admitted only when it brings all of:

1. where the solver computes a field, that field carried on the solver's own
   mesh, with nothing reduced inside the bridge;
2. checkpoint, restore and commit for the coupling loop, or a refusal by name of
   the coupling modes it cannot support;
3. whatever the solver conserves, reported as a residual beside the result;
4. a check against a closed-form or published solution, skipped cleanly where
   the solver is not installed;
5. one shipped study that uses it coupled to something else.

Candidate directions, each to be evaluated on this machine against a case with
a known answer before anything is adopted. The solvers named were listed from
general knowledge; none has been installed or measured here.

| Physics | Today | Candidates to evaluate |
|---|---|---|
| Uncertainty, sensitivity and optimisation, as a study type that every bridge inherits | the study types' own sweeps | OpenTURNS or SALib; SciPy or NLopt |
| Fluid-structure interaction | none | OpenFOAM and CalculiX coupled through preCICE, with a moving interface |
| Wind turbines and farm wakes | hand-written physics under shipped studies | FLORIS, OpenFAST |
| Batteries and electrochemical cells | none | PyBaMM |
| Electrical grids | none | pandapower, OpenDSS |
| Electromagnetics: magnetostatics, eddy currents, induction heating | lumped Joule heating | Elmer FEM, GetDP; openEMS where waves matter |
| Multibody dynamics, mechanisms, granular flow | none | Project Chrono |
| Electrical networks and power electronics | lumped blocks | ngspice, or Modelica libraries through FMI |
| Deeper solid mechanics: quadratic elements, plasticity, creep, contact, modal and buckling steps | CalculiX, linear tetrahedra | more of CalculiX itself |
| Flow: turbulence, free surface, multiphase | OpenFOAM, conjugate heat transfer | the same OpenFOAM bridge |
| Larger conduction meshes | scikit-fem, CalculiX | DOLFINx, if the present ceiling is reached |

Other rows are on the map so that "can it do X" has a written answer, and would
be taken up only when a scenario asks for them: acoustics, photonics (Meep),
semiconductor devices (DEVSIM), groundwater and geomechanics (MODFLOW through
FloPy, OpenGeoSys, PFLOTRAN), process flowsheets (DWSIM, IDAES), buildings
(EnergyPlus through FMI), biomechanics and neurons (FEBio, OpenSim, NEURON,
Brian2), orbits and spacecraft environment (REBOUND, Basilisk, GMAT), and
atomistic materials only as producers of properties (LAMMPS, OpenMM, PySCF).
Plasma physics is said to be out of reach on a desktop.

**What no bridge will fix.** Some things are missing from the solvers, not from
the app, and the app should say so rather than draw a confident picture: the
exact course of a chaotic system, where only statistics are predictable;
quantities computed from fitted correlations and valid only inside their fit
(turbulence closures, boiling and critical heat flux, friction, wear, corrosion,
ageing); and anything with no measurement to validate against.

## 3. Toward a scoped reactor-analysis use

A longer direction is to narrow the app, for one selected small modular reactor
concept and one engineering question, into an analysis environment whose
results carry their evidence and their limits. It would not aim at every reactor
technology, and it would not be regulatory approval; licensing use would need a
separate programme of its own.

The claims would be kept apart - code verification, solution verification,
experimental validation, fitness for the intended use, and software quality
assurance - since none of them establishes the others. The steps, in order:

1. **Intended use.** One technology, one question, its quantities of interest
   and application range; a ranked table of the phenomena that matter and the
   knowledge gaps; the experimental data that could test each critical output.
2. **Quality assurance.** A chain from requirement to design, test, evidence and
   review; the applicable standards identified clause by clause before any
   clause is called met.
3. **Data, model and run identity.** Every material and data entry with its
   source, units, conditions and uncertainty; a run manifest from which a saved
   study can be rebuilt in a clean environment.
4. **Numerical verification.** Analytical and manufactured solutions, field
   transfers, restart and rollback, unit and coordinate checks; resolution
   studies with spatial, temporal, coupling and solver-tolerance effects
   separated; Monte Carlo sampling error reported on its own.
5. **Each specialist model assessed** against separate-effects experiments within
   the chosen scope; agreement between codes counts only as supporting evidence.
6. **One coupled component or subsystem end to end**, with its conservation
   accounting, coupling residuals and experimental assessment.
7. **Selected system behaviour and transients**, only where the intended use
   requires them, with scaling between experiment and application assessed.
8. **Combined uncertainty and applicability** at the level of the decision, with
   unknown contributions not taken as zero.
9. **Independent reproduction** of the result by someone who did not set it up,
   and release of the documented applicability range only.
