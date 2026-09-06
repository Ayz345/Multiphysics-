"""
g4examples.py - worked scenarios for the system simulator.

Each one is a small, complete model of something Geant4 alone cannot answer, and
each is meant to be opened, run, and then pulled apart. They are starting points
with defensible numbers, not validated models: the rate constants, G values and
damage parameters are literature-typical values chosen to make a scenario behave
correctly, and every one of them should be replaced with a value you have
checked before any of this supports a conclusion.

    import g4examples
    system = g4examples.build("radiolysis")

Nothing here is written on import.
"""

import g4blocks          # noqa: F401 - registers the block types
import g4physics         # noqa: F401
from g4system import System

MODULE_VERSION = 1


def _place(system, name, x, y):
    system.blocks[name].pos = (x, y)


# ---------------------------------------------------------------------------

def radiolysis():
    """Water under a gamma field: radicals appear, react, and settle."""
    s = System("Water radiolysis")
    s.description = (
        "A constant gamma dose rate drives the primary radiolysis of pure, "
        "de-aerated water. G values produce the primary species; the reaction "
        "set then decides what survives. Watch H2 and H2O2 accumulate while the "
        "radical concentrations reach a steady state within milliseconds - that "
        "separation of timescales is what makes this a stiff problem, and why "
        "the solver is set to ros2.\n\n"
        "Rate constants are room-temperature values of the kind compiled by "
        "Buxton and co-workers, in 1/(M s). Check them against your own "
        "reference before using this for anything real. Dissolved oxygen, which "
        "changes the picture completely, is not included.")
    s.solver.update({"integrator": "ros2", "t_end": 100.0, "dt": 1.0,
                     "rtol": 1e-6, "atol": 1e-18})

    s.add(_block("const", "gamma_field", {"value": 10.0}))
    s.add(_block("reactions", "water", {
        "species": ("e_aq = 0\nOH = 0\nH = 0\nH2 = 0\n"
                    "H2O2 = 0\nHO2 = 0\nOHm = 0"),
        "g_values": ("e_aq = 2.6\nOH = 2.7\nH = 0.6\n"
                     "H2 = 0.45\nH2O2 = 0.7"),
        "density": 1.0,
        "reactions": (
            "# Radical-radical termination\n"
            "OH + OH -> H2O2        ; k=5.5e9\n"
            "H + H -> H2            ; k=7.8e9\n"
            "e_aq + OH -> OHm       ; k=3.0e10\n"
            "H + OH -> 0            ; k=7.0e9\n"
            "e_aq + e_aq -> H2 + 2 OHm ; k=5.5e9\n"
            "e_aq + H -> H2 + OHm   ; k=2.5e10\n"
            "# Radicals attacking the molecular products\n"
            "e_aq + H2O2 -> OH + OHm ; k=1.1e10\n"
            "OH + H2 -> H           ; k=4.2e7\n"
            "OH + H2O2 -> HO2       ; k=2.7e7\n"
            "OH + HO2 -> 0          ; k=6.6e9\n"),
    }))
    s.add(_block("probe", "peroxide"))
    s.connect("gamma_field", "out", "water", "dose_rate")
    s.connect("water", "H2O2", "peroxide", "in")
    _place(s, "gamma_field", 40, 120)
    _place(s, "water", 280, 60)
    _place(s, "peroxide", 560, 120)
    return s


def beam_heating():
    """A live Geant4 beam heating a target, with the beam backing off."""
    s = System("Beam heating with feedback")
    s.description = (
        "Geant4 runs once per macro step and reports how much energy the beam "
        "deposited. That becomes a heating power, the target warms, and a "
        "controller reduces the beam current to hold it at 320 K. The next "
        "Geant4 step then runs at the new current - the loop is closed through "
        "a real Monte Carlo simulation.\n\n"
        "The Geant4 block uses whichever project configuration is open on the "
        "Geant4 pages unless you point it at a saved one. The first macro step "
        "compiles the project, which takes a few minutes; every step after that "
        "is one run of the built executable.\n\n"
        "Before trusting the temperature: set the sensitive mass to match your "
        "actual scoring volume, and raise events per step until the step-to-step "
        "scatter in the deposited energy is smaller than the effect you are "
        "looking at.")
    s.solver.update({"integrator": "rk45", "t_end": 600.0, "dt": 30.0})

    s.add(_block("geant4_live", "geant4", {
        "events_per_step": 2000, "rate": 1e11, "sensitive_mass": 0.05,
        "energy_MeV": 6.0, "cache_tolerance": 0.0}))
    s.add(_block("thermal_mass", "target", {
        "mass": 0.05, "cp": 4182.0, "T0": 293.15}))
    s.add(_block("thermal_link", "cooling", {
        "mode": "convection", "h": 60.0, "area": 0.02}))
    s.add(_block("sum", "heat_balance", {"n_inputs": 2, "signs": "+ -"}))
    s.add(_block("pid", "current_control", {
        "kp": 5e9, "ki": 2e8, "kd": 0.0, "lower": 0.0, "upper": 5e11}))
    s.add(_block("const", "setpoint", {"value": 320.0}))
    s.add(_block("threshold", "overheat", {"limit": 360.0, "direction": "above"}))

    s.connect("geant4", "power", "heat_balance", "in1")
    s.connect("cooling", "q", "heat_balance", "in2")
    s.connect("heat_balance", "out", "target", "q_in")
    s.connect("target", "T", "cooling", "T_hot")
    s.connect("setpoint", "out", "current_control", "setpoint")
    s.connect("target", "T", "current_control", "measurement")
    s.connect("current_control", "out", "geant4", "rate")
    s.connect("target", "T", "overheat", "in")
    _place(s, "setpoint", 40, 300)
    _place(s, "current_control", 220, 280)
    _place(s, "geant4", 430, 40)
    _place(s, "heat_balance", 680, 90)
    _place(s, "target", 860, 90)
    _place(s, "cooling", 680, 250)
    _place(s, "overheat", 1060, 200)
    return s


def lattice_damage():
    """Neutron flux to displacement damage to swelling in a steel component."""
    s = System("Lattice damage and swelling")
    s.description = (
        "A fast neutron flux displaces atoms; the surviving vacancies and "
        "interstitials evolve under rate theory; the accumulated damage drives "
        "swelling and hardening. The run covers three years at 30-day steps.\n\n"
        "Chain of models, each with its own caveats - read the block "
        "descriptions. In short: the NRT convention overestimates surviving "
        "defects, so the cascade survival efficiency is set to 0.3; the rate "
        "theory is mean-field with fixed sink strengths, which real "
        "microstructure is not; and the swelling correlation is an austenitic "
        "steel rule of thumb with no temperature dependence built in.")
    s.solver.update({"integrator": "ros2", "t_end": 9.46e7, "dt": 2.6e6,
                     "rtol": 1e-5, "atol": 1e-24})

    s.add(_block("const", "neutron_flux", {"value": 1e14}))
    s.add(_block("const", "operating_T", {"value": 673.0}))
    s.add(_block("dpa", "damage", {
        "source": "flux", "sigma_d": 1500.0, "E_d": 40.0,
        "molar_mass": 55.85, "efficiency": 0.3}))
    s.add(_block("defects", "microstructure", {
        "Dv0": 1e-5, "Emv": 1.3, "Di0": 1e-7, "Emi": 0.3,
        "kv2": 1e14, "ki2": 1.05e14}))
    s.add(_block("swelling", "component", {
        "rate": 1.0, "incubation": 10.0, "yield0": 250.0}))
    s.add(_block("expr", "void_density", {
        "inputs": "Cv",
        "formula": "Cv / 1.18e-29 * 1e-4",
        "out_quantity": "density", "out_unit": "1/m3"}))

    s.connect("neutron_flux", "out", "damage", "flux")
    s.connect("damage", "defect_rate", "microstructure", "defect_rate")
    s.connect("operating_T", "out", "microstructure", "T")
    s.connect("damage", "dpa", "component", "dpa")
    s.connect("microstructure", "Cv", "void_density", "Cv")
    s.connect("void_density", "out", "component", "defect_density")
    _place(s, "neutron_flux", 40, 60)
    _place(s, "operating_T", 40, 200)
    _place(s, "damage", 250, 60)
    _place(s, "microstructure", 470, 150)
    _place(s, "void_density", 700, 230)
    _place(s, "component", 900, 90)
    return s


def cable_ageing():
    """Polymer insulation losing molecular weight under a duty-cycled source."""
    s = System("Cable insulation ageing")
    s.description = (
        "Cable insulation beside a source that runs eight hours a day. Chain "
        "scission accumulates with absorbed dose and the number-average "
        "molecular weight falls; the monitor latches when it drops through half "
        "its original value.\n\n"
        "The dose rate here is a plain schedule. Replace the pulse block with a "
        "Geant4 (live) block, or with a point-source block driven by a decay "
        "chain, to get the dose rate from transport rather than by assertion. "
        "Note that this model is for an inert environment: irradiation in air is "
        "oxidation-limited and behaves quite differently.")
    s.solver.update({"integrator": "rk45", "t_end": 3.15e7, "dt": 3600.0})

    s.add(_block("pulse", "duty_cycle", {
        "amplitude": 0.05, "baseline": 0.0, "period": 86400.0,
        "width": 28800.0, "t_start": 0.0}))
    s.add(_block("bond_damage", "insulation", {
        "G_scission": 1.5, "G_crosslink": 0.3, "Mn0": 1e5,
        "bond_density": 35.0}))
    s.add(_block("threshold", "end_of_life", {
        "limit": 5e4, "direction": "below"}))
    s.connect("duty_cycle", "out", "insulation", "dose_rate")
    s.connect("insulation", "Mn", "end_of_life", "in")
    _place(s, "duty_cycle", 40, 120)
    _place(s, "insulation", 300, 90)
    _place(s, "end_of_life", 580, 140)
    return s


def generator():
    """A Mo-99 / Tc-99m generator being fed by an irradiation schedule."""
    s = System("Mo-99 generator")
    s.description = (
        "Mo-99 is produced while a target sits in a flux, then decays to Tc-99m "
        "with its 87.5 percent branch. Production is a schedule rather than a "
        "constant, which is exactly the case a closed-form Bateman solution "
        "cannot cover - the chain is integrated alongside everything else "
        "instead.\n\n"
        "The dose rate at one metre follows the total activity through a "
        "specific gamma-ray constant, which is a planning estimate for a point "
        "source in air, not a survey result.")
    s.solver.update({"integrator": "rk45", "t_end": 6.048e5, "dt": 600.0})

    s.add(_block("pulse", "irradiation", {
        "amplitude": 1e13, "period": 6.048e5, "width": 1.728e5,
        "n_pulses": 1}))
    s.add(_block("decay_chain", "chain", {
        "nuclides": "Mo99 = 65.94 h\nTc99m = 6.007 h\nTc99 = 2.111e5 y",
        "initial": "Mo99 = 0",
        "chain": ("Mo99 -> Tc99m : 0.875\n"
                  "Mo99 -> Tc99 : 0.125\n"
                  "Tc99m -> Tc99 : 1.0")}))
    s.add(_block("source_dose", "survey_point", {
        "gamma_constant": 1.9e-14, "distance": 1.0}))
    s.connect("irradiation", "out", "chain", "production")
    s.connect("chain", "total_Bq", "survey_point", "activity")
    _place(s, "irradiation", 40, 120)
    _place(s, "chain", 290, 60)
    _place(s, "survey_point", 600, 140)
    return s


def thermal_gradient():
    """Beam power into a rod, cooled at one end - where the gradient matters."""
    s = System("Target temperature profile")
    s.description = (
        "The same deposited power, but resolved along a target rather than "
        "lumped into one temperature. Heat is distributed through a ten-node bar "
        "cooled at its right-hand face; the centre runs far hotter than the "
        "average, which is the whole reason to resolve it.\n\n"
        "Swap the constant for a Geant4 (live) block to drive the profile from "
        "real transport. Deposition is spread uniformly here, which a real depth "
        "profile is not - for a Bragg peak, distribute the power yourself with "
        "several bars in series.")
    s.solver.update({"integrator": "rk45", "t_end": 300.0, "dt": 2.0})

    s.add(_block("step", "beam_power", {"before": 0.0, "after": 40.0,
                                        "t_step": 10.0}))
    s.add(_block("thermal_bar", "target", {
        "n_nodes": 10, "length": 0.1, "area": 1e-4, "k": 200.0,
        "rho": 2700.0, "cp": 896.0, "T0": 293.15,
        "left_bc": "insulated", "right_bc": "convective", "h": 500.0,
        "distribute_heat": True}))
    s.add(_block("const", "coolant", {"value": 293.15}))
    s.connect("beam_power", "out", "target", "q_in")
    s.connect("coolant", "out", "target", "T_right")
    _place(s, "beam_power", 40, 80)
    _place(s, "coolant", 40, 230)
    _place(s, "target", 320, 90)
    return s


EXAMPLES = [
    ("radiolysis", "Water radiolysis",
     "Gamma dose rate into a stiff radical reaction network."),
    ("thermal_gradient", "Target temperature profile",
     "Beam power along a cooled rod, resolved node by node."),
    ("cable_ageing", "Cable insulation ageing",
     "Chain scission and molecular weight against a duty-cycled dose."),
    ("lattice_damage", "Lattice damage and swelling",
     "Neutron flux to dpa to defect kinetics to swelling."),
    ("generator", "Mo-99 generator",
     "A decay chain fed by an irradiation schedule."),
    ("beam_heating", "Beam heating with feedback (needs Geant4)",
     "A live Geant4 run in a closed temperature control loop."),
]

_BUILDERS = {
    "radiolysis": radiolysis,
    "beam_heating": beam_heating,
    "lattice_damage": lattice_damage,
    "cable_ageing": cable_ageing,
    "generator": generator,
    "thermal_gradient": thermal_gradient,
}


def _block(type_name, name, params=None):
    from g4system import make_block
    return make_block(type_name, name, params)


def build(key):
    """Build one example System by key. Raises KeyError for an unknown one."""
    if key not in _BUILDERS:
        raise KeyError(f"no example called {key!r}. Available: "
                       f"{', '.join(sorted(_BUILDERS))}")
    return _BUILDERS[key]()
