"""
23. A fuel pin: Monte Carlo heating and a finite-element temperature, both ways

    python scenarios/s23_coupled_pin.py

The first shipped study whose physics is computed by solvers rather than by
methods written here, and the first to close a loop between two of them.

A 40 cm UO2 pin (radius 0.41 cm, 4.9 % enriched) in a square cell of water.
OpenMC transports neutrons through it and tallies where the heat is deposited
on a cylindrical mesh of its own: 4 rings, 8 sectors and 40 slices, each bin a
real volume at a real place. preCICE carries those watts onto a tetrahedral
mesh of the same pin, and scikit-fem - the app's adopted finite-element
backend, `g4fem` - solves steady conduction on it with the pin's surface held
at 900 K and its ends insulated. That temperature goes back to OpenMC, each of
the pin's eight axial transport cells taking the field's mean by volume over
the part of the mesh OpenMC's own geometry puts inside it, and the transport
runs again at the temperature it has just caused. The two are iterated until
neither moves by more than the Monte Carlo scatter lets it be seen to move.

Who owns what. The fuel's temperature is meshfem's: nothing else writes it,
and the model's own record of the body is held, not integrated. The heating is
OpenMC's. The water is part of OpenMC's model at the temperature that model
states; it is not a body here.

What the loop can and cannot resolve. A Picard iteration on a Monte Carlo
answer cannot settle below the scatter of the tallies it iterates on, in any
norm; it reaches that floor after one feedback and stays there, fixed seed or
not. So convergence here means one feedback, then agreement within twice the
Monte Carlo floor: the coupling tolerance of 0.02 sits over the 0.010 of the
watts that move between two transport runs at 2.4 million histories, measured
on this pin. The answer's own Monte Carlo spread, from a second seed, is
stated beside every number rather than hidden by the fixed one. What the
temperature changes is resolved in k and in the total heat; its effect on the
shape of the heating is smaller than the noise. See stage 5c.

The clock. Both solvers are steady, so they are asked once, before the clock
starts, and their loop is solved then; the two macro steps that follow change
nothing and exist so that the study can be stopped halfway, written to a
restart record and continued, which is how a run's reproducibility is
checked. Refining the time step is therefore not a question this study has.

The check with the real solvers is `tests/check_coupled_study.py`.
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
for path in (HERE, os.path.dirname(HERE)):
    if path not in sys.path:
        sys.path.insert(0, path)

import common as c
import g4molecule
import g4study

RADIUS_CM, HALF_HEIGHT_CM = 0.41, 20.0
SURFACE = 900.0                 # K, the pin's held surface, as its connection says
MESH_SIZE = 0.0015              # m, the tetrahedra's size: what a mesh ladder refines
COUPLING_TOL = 0.02             # against a measured floor of about 0.01; see above
COUPLING_ITERS = 8
COUPLING_RELAX = 1.0
WORKDIR = "engine_runs"


def build():
    """The pin, as a study whose answer two solvers compute together."""
    spec = c.system([dict(c.tube("Fuel", 0.0, RADIUS_CM, HALF_HEIGHT_CM),
                          sensitive=True)])
    fuel = c.fill(spec, "Fuel",
                  mixture=g4molecule.Mixture([(g4molecule.lookup("UO2"), 1)],
                                             density=10.4),
                  temperature=SURFACE, fixed=True)
    fuel.notes = ("Its temperature is the finite-element solve's (meshfem) and "
                  "nobody else's; the model holds this body at its starting "
                  "temperature and integrates nothing for it.")

    s = c.study("Fuel pin: Monte Carlo heating and finite-element temperature, "
                "both ways", kind="steady_state", t_end=2.0, dt=1.0)
    c.goal(s, "What is the fuel's mean temperature, with its heating and its "
              "temperature solved together?", "temperature", ["Fuel"])
    c.goal(s, "How hot is the hottest place in the fuel?", "temperature",
           ["Fuel"])
    c.goal(s, "How hot is the fuel on its axis, half way up?", "temperature",
           ["Fuel"])
    # k is recorded - OpenMC answers it at every call - and is not a goal: a
    # goal on a quantity that belongs to no body is accepted today and never
    # answered, which stage 5c records as open.
    s.goals[0].reduce = "volume_mean"
    s.goals[1].reduce = "max"
    s.goals[2].reduce = "probe(0, 0, 0)"
    s.engine_uses = [
        g4study.EngineUse(
            "openmc", usage="precompute", produces=["heat_source", "k_eff"],
            params={"config": "examples/engines/pin_loop.json",
                    "workdir": WORKDIR},
            why="Where the neutrons deposit their heat, bin by bin on a mesh of "
                "its own, at the temperature each axial slice of fuel is at. "
                "Iterated with the conduction solve until they agree, which "
                "here means one feedback, then agreement within twice the "
                "Monte Carlo floor: the coupling tolerance of 0.02 sits over "
                "the 0.010 of the watts that move between two transport runs "
                "at these histories, measured on this pin.",
            pinned=True),
        g4study.EngineUse(
            "meshfem", usage="precompute",
            produces=["temperature", "energy_balance"],
            params={"config": "examples/engines/pin_loop_meshfem.json",
                    "workdir": WORKDIR, "mesh_size": MESH_SIZE,
                    "map": {"heat_source": "scaled-consistent:rbf"}},
            why="The fuel's temperature, which is this solve's and nobody "
                "else's: conduction on tetrahedra of the pin, with the heat "
                "carried onto their nodes by preCICE and the surface held at "
                "900 K.",
            pinned=True),
    ]
    s.schedule.update(coupling="picard", coupling_tol=COUPLING_TOL,
                      coupling_iters=COUPLING_ITERS,
                      coupling_relax=COUPLING_RELAX)
    return s, spec


# Stage B5, P-7: studies/29_uncertainty_pin.json, the same pin asked how sure its answers are.
SOURCE_RATE, SOURCE_RATE_SD = 2.7e14, 1.35e13   # neutrons/s: pin_loop.json's, and 5 % of it
CONDUCTIVITY_LOW, CONDUCTIVITY_HIGH = 2.5, 3.5  # W/(m K), about pin_loop_meshfem.json's 3.0
SAMPLES = 32


def sampled():
    """The pin as `build` makes it, its power and its conductivity uncertain, and
    the watts the neutrons deposit asked beside its temperatures. Every trial
    runs at OpenMC's one seed, so the Monte Carlo scatter is not sampled into
    the spread: it is shown beside it."""
    s, spec = build()
    s.title = ("Fuel pin: its heating and its temperature, sampled over its "
               "power and its conductivity")
    s.study_type = "uncertainty"
    s.samples = SAMPLES
    c.goal(s, "How many watts do the neutrons deposit in the fuel?",
           "heat_source", ["Fuel"])
    s.vary = [
        g4study.Vary(target="engines.openmc.params.source_rate", kind="normal",
                     low=None, high=None, mean=SOURCE_RATE, sd=SOURCE_RATE_SD),
        g4study.Vary(target="engines.meshfem.params.conductivity",
                     kind="uniform", low=CONDUCTIVITY_LOW,
                     high=CONDUCTIVITY_HIGH),
    ]
    openmc, meshfem = s.engine_uses
    openmc.why += (
        " Sampled here: the source rate, which is the pin's power - normal "
        "about 2.7e14 neutrons per second, with a standard deviation of 5 %. "
        "Every trial runs at the same seed, 1729, so OpenMC's own scatter is "
        "not sampled into the spread this study reports: it is shown beside "
        "it, as the engine's statistical error on the watts. That error is an "
        "upper bound - the eight axial cells' deviations summed, since no "
        "tally over the whole fuel is named - about 10 W on 4,000 W. Run from "
        "the app's folder, the 32 trials write about 0.8 GB under "
        "engine_runs, about 25 MB a trial.")
    meshfem.why += (
        " Sampled here: the conductivity, uniform between 2.5 and 3.5 "
        "W/(m K), independent of the power.")
    return s, spec


def for_export(*args):
    """28 with no argument; 29, the same pin sampled, with "uncertainty"."""
    if args == ("uncertainty",):
        return sampled()
    return build()


def main():
    c.banner(23, "A fuel pin, heated by one solver and cooled by another",
             "two solvers, two meshes of one body, and a loop between them")
    print()
    s, spec = build()
    plan = c.contract(s, spec)
    if not plan.ready():
        print("   not runnable here: " + "; ".join(plan.problems + plan.unavailable))
        return 0
    result = c.run(s, spec)
    for line in result.describe():
        print("   " + line)
    print()
    print("   What is checked about this run - the path each quantity took, the")
    print("   ledger, the other backend - is tests/check_coupled_study.py.")
    return 0 if result.best() is not None else 1


if __name__ == "__main__":
    sys.exit(main())
